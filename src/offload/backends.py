"""Model backends: mock, Ollama-compatible local endpoint, and the Grok API.

Network calls go through a ``transport`` callable so tests can replace it:

    transport(method, url, headers, body_or_None, timeout) -> (status, parsed_json)
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from .tasks import SYSTEM, Case, build_prompt

Transport = Callable[[str, str, dict, "dict | None", float], "tuple[int, Any]"]

GROK_URL = "https://api.x.ai/v1/responses"
GROK_MODEL = "grok-4.7"
DEFAULT_LOCAL_URL = "http://localhost:11434"
DEFAULT_LOCAL_MODEL = "llama3.2"


class BackendError(Exception):
    pass


def urllib_transport(
    method: str, url: str, headers: dict, body: dict | None, timeout: float
) -> tuple[int, Any]:
    if not url.startswith(("http://", "https://")):
        raise BackendError(f"refusing non-http url {url!r}")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)  # noqa: S310 - scheme checked
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        return exc.code, {"error": detail}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BackendError(f"cannot reach {url}: {exc}") from exc


@dataclass
class Result:
    text: str
    latency_ms: float
    input_tokens: int
    output_tokens: int
    error: str = ""


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class Backend:
    name = "backend"
    kind = "base"
    mock = False

    def run(self, case: Case) -> Result:  # pragma: no cover - interface
        raise NotImplementedError


# --------------------------------------------------------------------------- mock


_LABEL_WORDS = {
    "billing": ["invoice", "payment", "charge", "receipt", "refund", "past due", "statement"],
    "support": ["broken", "repair", "help", "problem", "not working", "warranty", "squeak"],
    "sales": ["price", "quote", "buy", "in stock", "available", "order", "how much"],
    "vendor": ["catalog", "wholesale", "shipment", "purchase order", "restock", "dealer program"],
    "spam": ["winner", "crypto", "click here", "seo", "guaranteed", "limited time", "gift card"],
}

_MONEY_RE = re.compile(r"\$\s?([0-9][0-9,]*\.?[0-9]{0,2})")
_STOCK_RE = re.compile(r"(?i)\b(in stock|out of stock|sold out|backorder(?:ed)?|\d+\s+left)\b")
_DATE_RE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")
_INVOICE_RE = re.compile(r"(?i)\binvoice\s*(?:#|no\.?|number)?\s*[:\s]\s*([A-Z0-9-]{3,})")


def heuristic_answer(case: Case) -> dict[str, Any]:
    """A cheap rule-based guess, standing in for a small local model."""
    if case.task == "classify":
        text = " ".join(str(case.input.get(k, "")) for k in ("subject", "body")).lower()
        labels = case.labels or list(_LABEL_WORDS)
        scores = {lbl: sum(text.count(w) for w in _LABEL_WORDS.get(lbl, [])) for lbl in labels}
        best = max(labels, key=lambda lbl: (scores[lbl], -labels.index(lbl)))
        return {"label": best}
    if case.task == "changed":
        before, after = str(case.input.get("before", "")), str(case.input.get("after", ""))
        changed = (_MONEY_RE.findall(before) != _MONEY_RE.findall(after)) or (
            [s.lower() for s in _STOCK_RE.findall(before)]
            != [s.lower() for s in _STOCK_RE.findall(after)]
        )
        return {"changed": changed, "summary": "heuristic compare of prices and stock words"}
    text = str(case.input.get("text", ""))
    fields = case.fields or list((case.expected or {}).keys())
    out: dict[str, Any] = {}
    money = _MONEY_RE.findall(text)
    dates = _DATE_RE.findall(text)
    inv = _INVOICE_RE.search(text)
    for f in fields:
        if "invoice" in f:
            out[f] = inv.group(1) if inv else None
        elif "amount" in f or "total" in f:
            out[f] = float(money[-1].replace(",", "")) if money else None
        elif "due" in f or "date" in f:
            out[f] = dates[-1] if dates else None
        else:
            out[f] = None
    return out


class MockBackend(Backend):
    """Offline stand-in. Latency and tokens are simulated, never measured.

    ``style="heuristic"`` answers with simple rules (like a small local model);
    ``style="reference"`` echoes the fixture's expected answer when there is one
    (like a strong hosted model), falling back to the rules.
    """

    mock = True

    def __init__(
        self, name: str, style: str = "heuristic", base_ms: float = 150.0, ms_per_token: float = 0.4
    ):
        self.name = name
        self.kind = f"mock:{style}"
        self.style = style
        self.base_ms = base_ms
        self.ms_per_token = ms_per_token

    def run(self, case: Case) -> Result:
        prompt = build_prompt(case)
        if self.style == "reference" and case.expected is not None:
            key = {"classify": "label", "changed": "changed"}.get(case.task)
            answer = {key: case.expected} if key else dict(case.expected)
        else:
            answer = heuristic_answer(case)
        text = json.dumps(answer)
        tin, tout = estimate_tokens(SYSTEM + prompt), estimate_tokens(text)
        return Result(text, self.base_ms + self.ms_per_token * (tin + tout), tin, tout)


# --------------------------------------------------------------------------- local


class OllamaBackend(Backend):
    """Any endpoint that speaks Ollama's /api/chat (Ollama, and many local servers)."""

    kind = "local"

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        transport: Transport = urllib_transport,
        timeout: float = 60.0,
    ):
        self.base_url = (
            base_url or os.environ.get("OFFLOAD_LOCAL_URL") or DEFAULT_LOCAL_URL
        ).rstrip("/")
        self.model = model or os.environ.get("OFFLOAD_LOCAL_MODEL") or DEFAULT_LOCAL_MODEL
        self.transport = transport
        self.timeout = timeout
        self.name = f"local:{self.model}"

    def available(self) -> bool:
        try:
            status, _ = self.transport("GET", f"{self.base_url}/api/tags", {}, None, 1.5)
        except BackendError:
            return False
        return status == 200

    def run(self, case: Case) -> Result:
        prompt = build_prompt(case)
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
        }
        start = time.perf_counter()
        try:
            status, data = self.transport(
                "POST",
                f"{self.base_url}/api/chat",
                {"Content-Type": "application/json"},
                body,
                self.timeout,
            )
        except BackendError as exc:
            return Result("", (time.perf_counter() - start) * 1000, 0, 0, str(exc))
        ms = (time.perf_counter() - start) * 1000
        if status != 200 or not isinstance(data, dict):
            return Result("", ms, 0, 0, f"HTTP {status}: {str(data)[:200]}")
        text = ((data.get("message") or {}).get("content")) or data.get("response") or ""
        tin = int(data.get("prompt_eval_count") or estimate_tokens(SYSTEM + prompt))
        tout = int(data.get("eval_count") or estimate_tokens(text))
        return Result(text, ms, tin, tout)


# --------------------------------------------------------------------------- grok


def grok_output_text(data: dict) -> str:
    """Collect the text from a Responses API reply."""
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    parts: list[str] = []
    for item in data.get("output") or []:
        if not isinstance(item, dict):
            continue
        for content in item.get("content") or []:
            if isinstance(content, dict) and content.get("type") in ("output_text", "text"):
                parts.append(str(content.get("text", "")))
    return "".join(parts)


class GrokBackend(Backend):
    """xAI Grok via POST /v1/responses. The key comes only from $XAI_API_KEY."""

    kind = "grok"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        transport: Transport = urllib_transport,
        timeout: float = 60.0,
        url: str = GROK_URL,
    ):
        self.model = model or os.environ.get("OFFLOAD_GROK_MODEL") or GROK_MODEL
        self._key = api_key if api_key is not None else os.environ.get("XAI_API_KEY", "")
        self.transport = transport
        self.timeout = timeout
        self.url = url
        self.name = f"grok:{self.model}"

    def available(self) -> bool:
        return bool(self._key)

    def run(self, case: Case) -> Result:
        if not self._key:
            return Result("", 0.0, 0, 0, "XAI_API_KEY is not set")
        prompt = build_prompt(case)
        body = {
            "model": self.model,
            "input": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            "temperature": 0,
            "store": False,
        }
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"}
        start = time.perf_counter()
        try:
            status, data = self.transport("POST", self.url, headers, body, self.timeout)
        except BackendError as exc:
            return Result("", (time.perf_counter() - start) * 1000, 0, 0, str(exc))
        ms = (time.perf_counter() - start) * 1000
        if status != 200 or not isinstance(data, dict):
            return Result("", ms, 0, 0, f"HTTP {status}: {str(data)[:200]}")
        text = grok_output_text(data)
        usage = data.get("usage") or {}
        tin = int(usage.get("input_tokens") or estimate_tokens(SYSTEM + prompt))
        tout = int(usage.get("output_tokens") or estimate_tokens(text))
        return Result(text, ms, tin, tout)

    def __repr__(self) -> str:  # never print the key
        return f"GrokBackend(model={self.model!r}, key={'set' if self._key else 'unset'})"
