"""``offload`` command: compare backends on a fixture set.

By default nothing leaves the machine: two mock backends run. Pass --live to
use a real local model (Ollama-compatible) and/or Grok when they are available.
Live Grok calls cost money; run them only with the owner's OK.
"""

from __future__ import annotations

import argparse
import json
import sys
from importlib import resources
from pathlib import Path
from typing import Any

from . import __version__
from .backends import GrokBackend, MockBackend, OllamaBackend, urllib_transport
from .harness import load_cases, run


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


def pick_backends(args: argparse.Namespace, err: Any, transport=urllib_transport) -> list:
    if not args.live:
        return [
            MockBackend("mock-local", style="heuristic", base_ms=120, ms_per_token=0.6),
            MockBackend("mock-grok", style="reference", base_ms=450, ms_per_token=0.3),
        ]
    chosen = []
    if "local" in args.backend:
        local = OllamaBackend(args.local_url, args.local_model, transport=transport)
        if local.available():
            chosen.append(local)
        else:
            err.write(f"note: no local model at {local.base_url}; using mock-local instead\n")
            chosen.append(
                MockBackend("mock-local", style="heuristic", base_ms=120, ms_per_token=0.6)
            )
    if "grok" in args.backend:
        grok = GrokBackend(args.grok_model, transport=transport)
        if grok.available():
            chosen.append(grok)
        else:
            err.write("note: XAI_API_KEY is not set; using mock-grok instead\n")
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
    p.add_argument("--grok-model", help="Grok model (default grok-4.7)")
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
    args.backend = args.backend or ["local", "grok"]
    try:
        cases = load_cases(args.fixtures or default_fixtures())
    except (OSError, ValueError) as exc:
        err.write(f"offload: {exc}\n")
        return 1
    if args.task:
        cases = [c for c in cases if c.task in args.task]
    if not cases:
        err.write("offload: no cases to run\n")
        return 1
    backends = pick_backends(args, err, transport)
    report = run(cases, backends, dict(args.price))
    out.write(f"{len(cases)} cases x {len(backends)} backends\n\n")
    out.write(report.render() + "\n")
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8"
        )
        out.write(f"\nwrote {args.json_out}\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())


def main_entry() -> None:  # pragma: no cover - console script
    sys.exit(main())
