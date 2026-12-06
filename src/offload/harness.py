"""Run fixture cases through several backends and compare the answers."""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

from .backends import Backend, Result
from .tasks import Case, answers_match, expected_answer, normalize, parse_json_reply

# Prices in USD per 1M input / output tokens, used when the API does not report
# a call's cost. "grok" is the default model's December 2026 list price; mock
# rows use the same so mock and live reports are comparable. Override with
# --price NAME=IN,OUT. Live Grok rows use the cost the API reports per call.
DEFAULT_PRICES = {
    "local": (0.0, 0.0),
    "grok": (1.25, 2.50),
    "mock:heuristic": (0.0, 0.0),
    "mock:reference": (1.25, 2.50),
}


def load_cases(path: str | Path) -> list[Case]:
    cases = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            cases.append(Case.from_dict(json.loads(line)))
        except (ValueError, KeyError) as exc:
            raise ValueError(f"{path}:{n}: {exc}") from exc
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path}: duplicate case ids")
    return cases


@dataclass
class Row:
    case: Case
    results: dict[str, Result] = field(default_factory=dict)
    answers: dict[str, Any] = field(default_factory=dict)


@dataclass
class Report:
    backends: list[Backend]
    rows: list[Row]
    prices: dict[str, tuple[float, float]]

    # ---- metrics -----------------------------------------------------------

    def cost(self, backend: Backend) -> float:
        explicit = self.prices.get(backend.name)
        pin, pout = explicit or self.prices.get(backend.kind, (0.0, 0.0))
        total = 0.0
        for r in self.rows:
            res = r.results[backend.name]
            if res.cost_usd is not None and not explicit:
                total += res.cost_usd
            else:
                total += (res.input_tokens * pin + res.output_tokens * pout) / 1_000_000
        return total

    def cost_reported(self, backend: Backend) -> bool:
        """True when every billed call's cost came from the API itself."""
        billed = [
            r.results[backend.name] for r in self.rows if r.results[backend.name].input_tokens
        ]
        return bool(billed) and all(res.cost_usd is not None for res in billed)

    def accuracy(self, backend: Backend, task: str | None = None) -> tuple[int, int]:
        hit = total = 0
        for r in self.rows:
            if task and r.case.task != task:
                continue
            exp = expected_answer(r.case)
            if exp is None:
                continue
            total += 1
            hit += answers_match(r.case.task, r.answers[backend.name], exp)
        return hit, total

    def agreement(self, a: Backend, b: Backend, task: str | None = None) -> tuple[int, int]:
        hit = total = 0
        for r in self.rows:
            if task and r.case.task != task:
                continue
            total += 1
            hit += answers_match(r.case.task, r.answers[a.name], r.answers[b.name])
        return hit, total

    def disagreements(self) -> list[Row]:
        out = []
        for r in self.rows:
            vals = [r.answers[b.name] for b in self.backends]
            if any(not answers_match(r.case.task, vals[0], v) for v in vals[1:]):
                out.append(r)
        return out

    def tasks(self) -> list[str]:
        seen: list[str] = []
        for r in self.rows:
            if r.case.task not in seen:
                seen.append(r.case.task)
        return seen

    def recommend(self, threshold: float = 0.9) -> list[str]:
        """Per task: is the cheapest backend good enough to take the work?"""
        if len(self.backends) < 2:
            return []
        cheap = min(self.backends, key=self.cost)
        strong = max(self.backends, key=self.cost)
        lines = []
        for task in self.tasks():
            hit, total = self.accuracy(cheap, task)
            if total:
                rate, basis = hit / total, "of expected answers"
            else:
                hit, total = self.agreement(cheap, strong, task)
                rate, basis = (hit / total if total else 0.0), f"agreement with {strong.name}"
            verdict = "offload" if rate >= threshold else "keep on the stronger model"
            lines.append(f"{task}: {verdict} ({cheap.name} {hit}/{total} {basis})")
        return lines

    # ---- output --------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        summary = []
        for b in self.backends:
            lat = [r.results[b.name].latency_ms for r in self.rows]
            hit, total = self.accuracy(b)
            summary.append(
                {
                    "backend": b.name,
                    "mock": b.mock,
                    "accuracy": [hit, total],
                    "errors": sum(1 for r in self.rows if r.results[b.name].error),
                    "latency_ms_median": round(statistics.median(lat), 1) if lat else 0,
                    "latency_ms_p90": round(_p90(lat), 1) if lat else 0,
                    "input_tokens": sum(r.results[b.name].input_tokens for r in self.rows),
                    "output_tokens": sum(r.results[b.name].output_tokens for r in self.rows),
                    "est_cost_usd": round(self.cost(b), 6),
                    "cost_source": "api" if self.cost_reported(b) else "rates",
                }
            )
        pairs = [
            {"a": a.name, "b": b.name, "agree": list(self.agreement(a, b))}
            for a, b in combinations(self.backends, 2)
        ]
        cases = [
            {
                "id": r.case.id,
                "task": r.case.task,
                "expected": expected_answer(r.case),
                "answers": dict(r.answers),
                "errors": {k: v.error for k, v in r.results.items() if v.error},
            }
            for r in self.rows
        ]
        return {
            "summary": summary,
            "agreement": pairs,
            "cases": cases,
            "recommendations": self.recommend(),
        }

    def render(self) -> str:
        lines = []
        mocks = [b.name for b in self.backends if b.mock]
        if mocks and len(mocks) == len(self.backends):
            lines.append("MOCK MODE: no model was called; latency and tokens are simulated.")
            lines.append("")
        elif mocks:
            lines.append(
                f"PARTLY MOCK: {', '.join(mocks)} simulated (no model called); the rest are live."
            )
            lines.append("")
        w = max([22] + [len(b.name) for b in self.backends])
        head = (
            f"{'backend':<{w}} {'accuracy':>9} {'errors':>6} {'p50 ms':>8} {'p90 ms':>8} "
            f"{'tokens':>8} {'est. cost':>10}"
        )
        lines += [head, "-" * len(head)]
        for s in self.to_dict()["summary"]:
            hit, total = s["accuracy"]
            acc = f"{hit}/{total}" if total else "-"
            lines.append(
                f"{s['backend']:<{w}} {acc:>9} {s['errors']:>6} {s['latency_ms_median']:>8.0f} "
                f"{s['latency_ms_p90']:>8.0f} {s['input_tokens'] + s['output_tokens']:>8} "
                f"${s['est_cost_usd']:>9.4f}"
            )
        if len(self.backends) > 1:
            lines.append("")
            lines.append("agreement by task:")
        for a, b in combinations(self.backends, 2):
            parts = []
            for task in self.tasks():
                hit, total = self.agreement(a, b, task)
                parts.append(f"{task} {hit}/{total}")
            hit, total = self.agreement(a, b)
            lines.append(f"  {a.name} vs {b.name}: " + ", ".join(parts) + f"  (all {hit}/{total})")
        dis = self.disagreements()
        if dis:
            lines.append("")
            lines.append("disagreements:")
            for r in dis:
                answers = dict(r.answers)
                if r.case.task == "extract" and all(isinstance(v, dict) for v in answers.values()):
                    keys = sorted({k for v in answers.values() for k in v})
                    diff = [
                        k for k in keys if len({json.dumps(v.get(k)) for v in answers.values()}) > 1
                    ]
                    answers = {name: {k: v.get(k) for k in diff} for name, v in answers.items()}
                vals = "; ".join(f"{k}={_short(v)}" for k, v in answers.items())
                lines.append(f"  {r.case.id} [{r.case.task}] {vals}")
        rec = self.recommend()
        if rec:
            lines.append("")
            lines.append("recommendation (threshold 90%):")
            lines += [f"  {line}" for line in rec]
        errs = [
            (r.case.id, b.name, r.results[b.name].error)
            for r in self.rows
            for b in self.backends
            if r.results[b.name].error
        ]
        if errs:
            lines.append("")
            lines.append("errors:")
            shown = set()
            for cid, name, msg in errs:
                if (name, msg) in shown:
                    continue
                shown.add((name, msg))
                lines.append(f"  {cid} {name}: {msg}")
        lines.append("")
        api = [b.name for b in self.backends if self.cost_reported(b)]
        if api:
            lines.append(f"cost for {', '.join(api)} is what the API reported per call.")
        if any(not self.cost_reported(b) for b in self.backends):
            lines.append(
                ("other costs" if api else "cost")
                + " uses list rates (USD per 1M tokens, Dec 2026); --price overrides."
            )
        return "\n".join(lines)


def _p90(values: list[float]) -> float:
    s = sorted(values)
    idx = max(0, min(len(s) - 1, int(round(0.9 * (len(s) - 1)))))
    return s[idx]


def _short(v: Any) -> str:
    text = json.dumps(v, sort_keys=True) if not isinstance(v, str) else v
    return text if len(text) <= 60 else text[:57] + "..."


def run(
    cases: list[Case], backends: list[Backend], prices: dict[str, tuple[float, float]] | None = None
) -> Report:
    if not backends:
        raise ValueError("need at least one backend")
    rows = []
    for case in cases:
        row = Row(case)
        for b in backends:
            res = b.run(case)
            row.results[b.name] = res
            row.answers[b.name] = (
                None if res.error else normalize(case.task, parse_json_reply(res.text), case)
            )
        rows.append(row)
    merged = dict(DEFAULT_PRICES)
    merged.update(prices or {})
    return Report(backends, rows, merged)
