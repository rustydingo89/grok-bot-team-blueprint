"""``offload`` command: compare backends on a fixture set.

By default nothing leaves the machine: two mock backends run. Pass --live to
use a real local model (Ollama-compatible) and/or Grok when they are available.
Live Grok calls cost money; run them only with the owner's OK.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from importlib import resources
from pathlib import Path
from typing import Any

from . import __version__
from .backends import (
    GROK_LIST_PRICES,
    GROK_MODEL,
    GrokBackend,
    MockBackend,
    OllamaBackend,
    estimate_tokens,
    urllib_transport,
)
from .harness import load_cases, run
from .tasks import SYSTEM, build_prompt

NO_KEY_NOTE = (
    "note: XAI_API_KEY is not set, so Grok runs as mock-grok (no network, no cost).\n"
    "      To call the real API: export XAI_API_KEY from your env or vault, then rerun.\n"
)


def default_fixtures() -> Path:
    return Path(str(resources.files("offload") / "fixtures" / "checks.jsonl"))


def parse_price(spec: str) -> tuple[str, tuple[float, float]]:
    name, sep, rates = spec.partition("=")
    pin, sep2, pout = rates.partition(",")
    if not sep or not sep2:
        raise argparse.ArgumentTypeError("use NAME=INPUT,OUTPUT (USD per 1M tokens)")
    try:
        return name, (float(pin), float(pout))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _non_negative(kind):
    def parse(text: str):
        try:
            value = kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
        if value < 0:
            raise argparse.ArgumentTypeError("must be 0 or more")
        return value

    return parse


def pick_backends(args: argparse.Namespace, err: Any, transport=urllib_transport) -> list:
    if not args.live:
        return [
            MockBackend("mock-local", style="heuristic", base_ms=120, ms_per_token=0.6),
            MockBackend("mock-grok", style="reference", base_ms=450, ms_per_token=0.3),
        ]
    chosen = []
    if "local" in args.backend:
        local = OllamaBackend(
            args.local_url, args.local_model, transport=transport, timeout=args.timeout
        )
        if local.available():
            chosen.append(local)
        else:
            err.write(
                f"note: no local model answered at {local.base_url}; using mock-local instead.\n"
                "      Start Ollama (`ollama serve`, `ollama pull llama3.2`) or pass --local-url.\n"
            )
            chosen.append(
                MockBackend("mock-local", style="heuristic", base_ms=120, ms_per_token=0.6)
            )
    if "grok" in args.backend:
        grok = GrokBackend(
            args.grok_model,
            transport=transport,
            timeout=args.timeout,
            retries=args.retries,
            budget_usd=args.budget,
        )
        if grok.available():
            chosen.append(grok)
        else:
            err.write(NO_KEY_NOTE)
            chosen.append(
                MockBackend("mock-grok", style="reference", base_ms=450, ms_per_token=0.3)
            )
    return chosen


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="offload", description=__doc__.splitlines()[0])
    p.add_argument("--version", action="version", version=f"offload {__version__}")
    p.add_argument("--fixtures", help="JSONL fixture file (default: bundled synthetic set)")
    p.add_argument(
        "--task",
        action="append",
        choices=["classify", "changed", "extract"],
        help="only run these task types",
    )
    p.add_argument(
        "--live",
        action="store_true",
        help="call real backends when available (Grok calls cost money)",
    )
    p.add_argument(
        "--backend",
        action="append",
        choices=["local", "grok"],
        help="with --live: which backends to use (default: both)",
    )
    p.add_argument(
        "--local-url",
        help="Ollama-compatible base URL (default $OFFLOAD_LOCAL_URL or http://localhost:11434)",
    )
    p.add_argument("--local-model", help="local model name (default $OFFLOAD_LOCAL_MODEL)")
    p.add_argument("--grok-model", help=f"Grok model (default $OFFLOAD_GROK_MODEL or {GROK_MODEL})")
    p.add_argument(
        "--limit",
        type=_non_negative(int),
        help="run only the first N cases (handy for a cheap first live run)",
    )
    p.add_argument(
        "--budget",
        type=_non_negative(float),
        default=0.50,
        help="with --live: stop calling Grok after this many USD (default 0.50)",
    )
    p.add_argument(
        "--timeout", type=_non_negative(float), default=30.0, help="seconds per call (default 30)"
    )
    p.add_argument(
        "--retries",
        type=_non_negative(int),
        default=2,
        help="retries on network errors, 429 and 5xx (default 2)",
    )
    p.add_argument(
        "--check",
        action="store_true",
        help="check the setup (fixtures, key, API reachability) without running cases; free",
    )
    p.add_argument(
        "--price",
        action="append",
        type=parse_price,
        default=[],
        help="NAME=IN,OUT USD per 1M tokens, NAME is a backend name or kind",
    )
    p.add_argument("--json", dest="json_out", help="also write the full report as JSON here")
    return p


def main(
    argv: list[str] | None = None, *, out: Any = None, err: Any = None, transport=urllib_transport
) -> int:
    out, err = out or sys.stdout, err or sys.stderr
    args = build_parser().parse_args(argv)
    if args.backend and not args.live:
        err.write("note: --backend only applies with --live; running in mock mode\n")
    args.backend = args.backend or ["local", "grok"]
    fixtures = args.fixtures or default_fixtures()
    try:
        cases = load_cases(fixtures)
    except (OSError, ValueError) as exc:
        err.write(f"offload: cannot load fixtures: {exc}\n")
        return 1
    if args.task:
        cases = [c for c in cases if c.task in args.task]
    if args.limit is not None:
        cases = cases[: args.limit]
    if args.check:
        return run_check(args, cases, fixtures, out, transport)
    if not cases:
        err.write("offload: no cases to run (check --fixtures, --task and --limit)\n")
        return 1
    backends = pick_backends(args, err, transport)
    for b in backends:
        if isinstance(b, GrokBackend):
            est = estimate_cost(b.model, cases)
            err.write(
                f"live: calling {b.name} for {len(cases)} cases "
                f"(rough estimate ${est:.4f}, budget ${args.budget:.2f}). This costs money.\n"
            )
            if est > args.budget:
                err.write("offload: the estimate is over --budget; use --limit or raise --budget\n")
                return 1
    report = run(cases, backends, dict(args.price))
    out.write(f"{len(cases)} cases x {len(backends)} backends\n\n")
    out.write(report.render() + "\n")
    if args.json_out:
        try:
            Path(args.json_out).write_text(
                json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8"
            )
        except OSError as exc:
            err.write(f"offload: cannot write {args.json_out}: {exc.strerror or exc}\n")
            return 1
        out.write(f"\nwrote {args.json_out}\n")
    for b in backends:
        if not b.mock and all(r.results[b.name].error for r in report.rows):
            err.write(f"offload: every call to {b.name} failed; see the errors above\n")
            return 2
    return 0


def estimate_cost(model: str, cases: list) -> float:
    """Rough upper-ish estimate before calling: prompt tokens plus ~60 output tokens a case."""
    in_rate, out_rate = GROK_LIST_PRICES.get(model, (2.0, 6.0))
    tin = sum(estimate_tokens(SYSTEM + build_prompt(c)) + 50 for c in cases)
    tout = 60 * len(cases)
    return (tin * in_rate + tout * out_rate) / 1_000_000


def run_check(args: argparse.Namespace, cases: list, fixtures: Any, out: Any, transport) -> int:
    """Print OK / WARN / FAIL lines for the setup. Never prints the key. Costs nothing."""
    fails = 0

    def line(level: str, text: str) -> None:
        nonlocal fails
        fails += level == "FAIL"
        out.write(f"{level:<4}  {text}\n")

    py = sys.version_info
    line("OK" if py >= (3, 9) else "FAIL", f"Python {py.major}.{py.minor}")
    line("OK" if cases else "FAIL", f"{len(cases)} cases loaded from {fixtures}")
    grok = GrokBackend(args.grok_model, transport=transport, timeout=min(args.timeout, 15))
    if not grok.available():
        line("WARN", "XAI_API_KEY is not set: Grok will run as mock-grok (fine for trying it)")
    else:
        line("OK", "XAI_API_KEY is set (value not shown)")
        ok, msg, ids = grok.check()
        if not ok:
            line("FAIL", f"xAI API: {msg}")
        else:
            line("OK", f"xAI API reachable, {msg}")
            aliases = set(ids) | {re.sub(r"-\d{4}(?=-|$)", "", i) for i in ids}
            if not ids or grok.model in aliases:
                line("OK", f"model {grok.model} available")
            else:
                text_models = [i for i in ids if "imagine" not in i]
                line(
                    "FAIL",
                    f"model {grok.model!r} is not in your model list; try one of: "
                    + ", ".join(text_models),
                )
    local = OllamaBackend(args.local_url, args.local_model, transport=transport)
    if local.available():
        line("OK", f"local model endpoint answering at {local.base_url}")
    else:
        line("WARN", f"no local model at {local.base_url} (optional; mock-local is used)")
    out.write("all good\n" if not fails else f"{fails} thing(s) to fix\n")
    return 1 if fails else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())


def main_entry() -> None:  # pragma: no cover - console script
    sys.exit(main())
