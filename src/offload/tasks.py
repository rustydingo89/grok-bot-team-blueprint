"""Task definitions: prompts, answer parsing and answer comparison."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

SYSTEM = (
    "You are a fast, careful checker for a small business. "
    "Answer with a single JSON object and nothing else."
)


@dataclass
class Case:
    """One fixture: a task, its input and (optionally) the expected answer."""

    id: str
    task: str
    input: dict[str, Any]
    expected: Any = None
    labels: list[str] = field(default_factory=list)
    fields: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Case:
        if d.get("task") not in TASKS:
            raise ValueError(f"case {d.get('id')!r}: unknown task {d.get('task')!r}")
        return cls(
            id=str(d["id"]),
            task=d["task"],
            input=dict(d.get("input", {})),
            expected=d.get("expected"),
            labels=list(d.get("labels", [])),
            fields=list(d.get("fields", [])),
        )


def classify_prompt(case: Case) -> str:
    labels = case.labels or ["sales", "support", "billing", "vendor", "spam"]
    return (
        "Classify this email into exactly one label from "
        + json.dumps(labels)
        + '. Reply as {"label": "<label>"}.\n\n'
        + f"Subject: {case.input.get('subject', '')}\n"
        + f"From: {case.input.get('from', '')}\n\n"
        + str(case.input.get("body", ""))
    )


def changed_prompt(case: Case) -> str:
    watch = case.input.get("watch_for", "price or stock changes")
    return (
        f"Compare two snapshots of a page. Only {watch} matter; ignore dates, "
        "ads, counters and reordering. "
        'Reply as {"changed": true|false, "summary": "<one short line>"}.\n\n'
        f"BEFORE:\n{case.input.get('before', '')}\n\nAFTER:\n{case.input.get('after', '')}"
    )


def extract_prompt(case: Case) -> str:
    fields_ = case.fields or list((case.expected or {}).keys())
    return (
        "Extract these fields from the document: "
        + json.dumps(fields_)
        + ". Use null for anything missing. Amounts are numbers without currency signs; "
        "dates are YYYY-MM-DD. Reply with a JSON object using exactly those keys.\n\n"
        + str(case.input.get("text", ""))
    )


PROMPTS = {"classify": classify_prompt, "changed": changed_prompt, "extract": extract_prompt}
TASKS = tuple(PROMPTS)


def build_prompt(case: Case) -> str:
    return PROMPTS[case.task](case)


_JSON_RE = re.compile(r"\{.*\}", re.S)


def parse_json_reply(text: str) -> dict[str, Any] | None:
    """Pull the first JSON object out of a model reply (tolerates code fences)."""
    if not text:
        return None
    try:
        val = json.loads(text)
        return val if isinstance(val, dict) else None
    except ValueError:
        pass
    m = _JSON_RE.search(text)
    if not m:
        return None
    try:
        val = json.loads(m.group(0))
    except ValueError:
        return None
    return val if isinstance(val, dict) else None


_ID_HINTS = ("invoice", "number", "no", "num", "id", "sku", "po", "ref", "code", "zip")
_MONEY_HINTS = ("amount", "total", "price", "cost", "balance", "qty", "quantity")


def _is_id_field(key: str | None) -> bool:
    """True for fields that hold identifiers, which compare as text, not numbers.

    "Invoice no. 5521" must stay "5521" (and "0098" must not become 98), while
    amount-like fields still compare as rounded numbers.
    """
    if not key:
        return False
    parts = key.strip().lower().replace("-", "_").replace(" ", "_").split("_")
    if any(h in parts for h in _MONEY_HINTS):
        return False
    return any(h in parts for h in _ID_HINTS)


def _norm_id(v: Any) -> Any:
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip().lower()


def _norm_scalar(v: Any, key: str | None = None) -> Any:
    if _is_id_field(key):
        return _norm_id(v)
    if isinstance(v, str):
        s = v.strip().lower()
        num = s.replace(",", "").lstrip("$")
        try:
            return round(float(num), 2)
        except ValueError:
            return s
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    return v


def normalize(task: str, reply: dict[str, Any] | None, case: Case | None = None) -> Any:
    """Reduce a parsed reply to the comparable answer for its task."""
    if reply is None:
        return None
    if task == "classify":
        label = reply.get("label")
        return str(label).strip().lower() if label is not None else None
    if task == "changed":
        val = reply.get("changed")
        if isinstance(val, str):
            return val.strip().lower() in ("true", "yes", "1")
        return bool(val) if val is not None else None
    if task == "extract":
        keys = (case.fields if case and case.fields else None) or sorted(reply)
        return {k: _norm_scalar(reply.get(k), k) for k in keys}
    raise ValueError(f"unknown task {task}")


def answers_match(task: str, a: Any, b: Any) -> bool:
    if a is None or b is None:
        return False
    if task == "extract":
        return isinstance(a, dict) and isinstance(b, dict) and a == b
    return a == b


def expected_answer(case: Case) -> Any:
    if case.expected is None:
        return None
    if case.task == "classify":
        return normalize("classify", {"label": case.expected}, case)
    if case.task == "changed":
        return normalize("changed", {"changed": case.expected}, case)
    return normalize("extract", dict(case.expected), case)
