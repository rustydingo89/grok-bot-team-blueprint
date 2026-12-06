#!/usr/bin/env python3
"""Pre-publish privacy check.

Scans tracked files (or a folder) for:
  * things that look like secrets (same patterns `kb` refuses),
  * your own private terms: business name, people, towns, domains, account names,
    one per line in an UNTRACKED file (default: .privacy-terms, which is gitignored),
  * email addresses and phone numbers outside reserved example ranges.

Known-fake values used in tests and demos (a dummy password, a fake phone number) can be
listed in a tracked .privacy-allow file, one per line.

Exit code 0 = clean, 1 = findings. Run it before making anything public.

    python tools/privacy_check.py                 # tracked files in this repo
    python tools/privacy_check.py --terms ~/my-terms.txt --path some/folder
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from teamkb.store import SECRET_PATTERNS  # noqa: E402

EMAIL = re.compile(r"\b[\w.+-]+@([\w-]+\.)+[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<![\d-])\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![\d-])")
SAFE_EMAIL_DOMAINS = (
    "example.com",
    "example.org",
    "example.net",
    "example.invalid",
    "users.noreply.github.com",
)
SAFE_PHONE = re.compile(r"555[\s.-]\d{3}[\s.-]\d{4}|\d{3}[\s.-]555[\s.-]01\d\d")
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip"}


def tracked_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"], capture_output=True, text=True, check=True
        ).stdout
        return [root / p for p in out.split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]


def load_terms(path: Path) -> list[str]:
    if not path.is_file():
        return []
    terms = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            terms.append(line)
    return terms


def allowed(text: str, allow: list[str]) -> bool:
    return any(a in text for a in allow)


def scan(
    files: list[Path], terms: list[str], skip: set[Path], allow: list[str] | None = None
) -> list[str]:
    allow = allow or []
    term_res = [
        (t, re.compile(r"(?i)(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])")) for t in terms
    ]
    findings = []
    for path in files:
        if path in skip or path.suffix.lower() in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            where = f"{path}:{n}"
            if "privacy-check: ignore" in line:
                continue
            for name, rx in SECRET_PATTERNS:
                m = rx.search(line)
                if m and not allowed(m.group(0), allow):
                    findings.append(f"{where}: possible secret ({name})")
            for term, rx in term_res:
                if rx.search(line):
                    findings.append(f"{where}: private term {term!r}")
            for m in EMAIL.finditer(line):
                if not m.group(0).lower().endswith(SAFE_EMAIL_DOMAINS) and not allowed(
                    m.group(0), allow
                ):
                    findings.append(f"{where}: email address {m.group(0)!r}")
            for m in PHONE.finditer(line):
                if not SAFE_PHONE.search(m.group(0)) and not allowed(m.group(0), allow):
                    findings.append(f"{where}: phone-like number {m.group(0)!r}")
    return findings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--path", default=".", help="repo or folder to scan")
    p.add_argument("--terms", default=".privacy-terms", help="file of private terms")
    p.add_argument(
        "--allow",
        default=".privacy-allow",
        help="tracked file of known-fake strings used in tests and demos",
    )
    args = p.parse_args(argv)
    root = Path(args.path).resolve()
    terms_path = Path(args.terms).resolve()
    terms = load_terms(terms_path)
    allow = load_terms(root / args.allow)
    findings = scan(tracked_files(root), terms, {terms_path}, allow)
    for f in findings:
        print(f)
    print(f"privacy check: {len(findings)} finding(s), {len(terms)} private term(s) loaded")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
