"""File-backed note store.

Layout of a knowledge base folder::

    <root>/
      .kb                      marker file (format version)
      notes/<id>.md            Markdown note: front matter + body
      notes/<id>.json          JSON note: metadata + "data"
      history/<id>.jsonl       one line per change, with the previous version

Every write goes to a temp file first and is then renamed into place, so a
crash or a reset mid-write never leaves a half-written note behind.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1
MARKER = ".kb"
KINDS = ("md", "json")

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
_TAG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")

# Patterns that look like credentials. Notes containing them are refused:
# secrets belong in env vars or a vault, never in shared memory.
SECRET_PATTERNS = [
    ("xAI-style API key", re.compile(r"\bxai-[A-Za-z0-9]{20,}")),
    ("OpenAI-style API key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "password assignment",
        re.compile(r"(?i)\b(password|passwd|pwd|secret|api[_-]?key)\s*[:=]\s*\S{6,}"),
    ),
]

# Patterns that look like personal data. These only warn: customer data
# should stay in the system of record, not in shared team memory.
PII_PATTERNS = [
    ("email address", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("phone number", re.compile(r"(?<!\d)(\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\d)")),
    ("card-like number", re.compile(r"(?<!\d)(?:\d[ -]?){13,16}(?!\d)")),
]


class KBError(Exception):
    """A user-facing error (bad input, missing note, refused content)."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slugify(text: str) -> str:
    slug = _SLUG_RE.sub("-", text.lower()).strip("-")
    return slug[:60].strip("-") or "note"


def normalize_tags(tags: list[str] | None) -> list[str]:
    out: list[str] = []
    for raw in tags or []:
        for part in str(raw).split(","):
            tag = part.strip().lower().lstrip("#")
            if not tag:
                continue
            if not _TAG_RE.match(tag):
                raise KBError(f"invalid tag {tag!r}: use letters, digits, - or _")
            if tag not in out:
                out.append(tag)
    return sorted(out)


def find_secrets(text: str) -> list[str]:
    return [name for name, rx in SECRET_PATTERNS if rx.search(text)]


def find_pii(text: str) -> list[str]:
    return [name for name, rx in PII_PATTERNS if rx.search(text)]


@dataclass
class Note:
    id: str
    title: str
    kind: str = "md"
    tags: list[str] = field(default_factory=list)
    owner: str = ""
    agent: str = ""
    created: str = ""
    updated: str = ""
    body: str = ""  # Markdown body (kind == "md")
    data: Any = None  # JSON payload (kind == "json")

    def meta(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "kind": self.kind,
            "tags": list(self.tags),
            "owner": self.owner,
            "agent": self.agent,
            "created": self.created,
            "updated": self.updated,
        }

    def to_dict(self) -> dict[str, Any]:
        d = self.meta()
        if self.kind == "json":
            d["data"] = self.data
        else:
            d["body"] = self.body
        return d

    def content_text(self) -> str:
        """Text used for search and content checks."""
        if self.kind == "json":
            return json.dumps(self.data, sort_keys=True, ensure_ascii=False)
        return self.body

    # ---- serialization -------------------------------------------------

    def serialize(self) -> str:
        if self.kind == "json":
            return json.dumps(self.to_dict(), indent=2, sort_keys=False, ensure_ascii=False) + "\n"
        lines = ["---"]
        for key, value in self.meta().items():
            if key == "kind":
                continue
            if key == "tags":
                value = ", ".join(value)
            lines.append(f"{key}: {_escape_fm(str(value))}")
        lines.append("---")
        body = self.body.rstrip("\n")
        return "\n".join(lines) + "\n\n" + body + "\n"

    @classmethod
    def parse(cls, text: str, kind: str) -> Note:
        if kind == "json":
            raw = json.loads(text)
            if not isinstance(raw, dict) or "id" not in raw:
                raise KBError("JSON note is missing its metadata")
            return cls(
                id=raw["id"],
                title=raw.get("title", raw["id"]),
                kind="json",
                tags=list(raw.get("tags", [])),
                owner=raw.get("owner", ""),
                agent=raw.get("agent", ""),
                created=raw.get("created", ""),
                updated=raw.get("updated", ""),
                data=raw.get("data"),
            )
        if not text.startswith("---\n"):
            raise KBError("Markdown note has no front matter")
        end = text.find("\n---\n", 4)
        if end == -1:
            raise KBError("Markdown note front matter is not closed")
        meta: dict[str, str] = {}
        for line in text[4:end].splitlines():
            if not line.strip():
                continue
            key, sep, value = line.partition(":")
            if not sep:
                raise KBError(f"bad front matter line: {line!r}")
            meta[key.strip()] = _unescape_fm(value.strip())
        body = text[end + 5 :]
        if body.startswith("\n"):
            body = body[1:]
        if "id" not in meta:
            raise KBError("Markdown note is missing an id")
        tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
        return cls(
            id=meta["id"],
            title=meta.get("title", meta["id"]),
            kind="md",
            tags=tags,
            owner=meta.get("owner", ""),
            agent=meta.get("agent", ""),
            created=meta.get("created", ""),
            updated=meta.get("updated", ""),
            body=body.rstrip("\n"),
        )


def _escape_fm(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n")


def _unescape_fm(value: str) -> str:
    out, i = [], 0
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            out.append("\n" if nxt == "n" else nxt)
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class Store:
    """A knowledge base rooted at one folder."""

    def __init__(self, root: str | os.PathLike[str]):
        self.root = Path(root)
        self.notes_dir = self.root / "notes"
        self.history_dir = self.root / "history"

    # ---- setup -----------------------------------------------------------

    @property
    def initialized(self) -> bool:
        return (self.root / MARKER).is_file()

    def init(self) -> bool:
        """Create the folder layout. Returns False if it already existed."""
        existed = self.initialized
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        self.history_dir.mkdir(parents=True, exist_ok=True)
        if not existed:
            atomic_write(self.root / MARKER, json.dumps({"format": FORMAT_VERSION}) + "\n")
            gitattributes = self.root / ".gitattributes"
            if not gitattributes.exists():
                atomic_write(gitattributes, "history/*.jsonl merge=union\n")
        return not existed

    def require(self) -> None:
        if not self.initialized:
            raise KBError(f"no knowledge base at {self.root} (run `kb init` first)")

    # ---- paths -------------------------------------------------------------

    def _path(self, note_id: str) -> Path | None:
        for kind in KINDS:
            p = self.notes_dir / f"{note_id}.{kind}"
            if p.is_file():
                return p
        return None

    def exists(self, note_id: str) -> bool:
        return self._path(note_id) is not None

    def _new_id(self, title: str) -> str:
        base = slugify(title)
        candidate, n = base, 2
        while self.exists(candidate):
            candidate = f"{base}-{n}"
            n += 1
        return candidate

    # ---- content checks --------------------------------------------------

    @staticmethod
    def check_content(note: Note) -> list[str]:
        """Raise on secrets; return a list of PII warnings."""
        text = note.title + "\n" + note.content_text()
        secrets = find_secrets(text)
        if secrets:
            raise KBError(
                "refused: note looks like it contains a secret ("
                + ", ".join(secrets)
                + "). Keep secrets in env vars or a vault, never in shared memory."
            )
        return find_pii(text)

    # ---- CRUD --------------------------------------------------------------

    def add(
        self,
        title: str,
        *,
        body: str = "",
        data: Any = None,
        kind: str = "md",
        tags: list[str] | None = None,
        owner: str = "",
        agent: str = "",
        note_id: str | None = None,
    ) -> tuple[Note, list[str]]:
        self.require()
        if kind not in KINDS:
            raise KBError(f"kind must be one of {KINDS}")
        title = title.strip()
        if not title:
            raise KBError("a note needs a title")
        if note_id:
            if not _ID_RE.match(note_id):
                raise KBError(f"invalid id {note_id!r}: use lowercase letters, digits and -")
            if self.exists(note_id):
                raise KBError(f"note {note_id!r} already exists (use `kb edit`)")
        else:
            note_id = self._new_id(title)
        now = utc_now()
        note = Note(
            id=note_id,
            title=title,
            kind=kind,
            tags=normalize_tags(tags),
            owner=owner,
            agent=agent,
            created=now,
            updated=now,
            body=body.rstrip("\n") if kind == "md" else "",
            data=data if kind == "json" else None,
        )
        warnings = self.check_content(note)
        atomic_write(self.notes_dir / f"{note.id}.{kind}", note.serialize())
        self._log(note.id, {"at": now, "agent": agent, "action": "add", "version": 1})
        return note, warnings

    def get(self, note_id: str, version: int | None = None) -> Note:
        self.require()
        if version is not None:
            return self._get_version(note_id, version)
        path = self._path(note_id)
        if path is None:
            raise KBError(f"no note {note_id!r}")
        kind = path.suffix.lstrip(".")
        try:
            return Note.parse(path.read_text(encoding="utf-8"), kind)
        except (ValueError, KBError) as exc:
            raise KBError(f"note {note_id!r} is damaged: {exc}") from exc

    def all(self) -> list[Note]:
        self.require()
        notes = []
        for path in sorted(self.notes_dir.iterdir()):
            if path.name.startswith(".") or path.suffix.lstrip(".") not in KINDS:
                continue
            notes.append(self.get(path.stem))
        return notes

    def list(
        self, *, tags: list[str] | None = None, owner: str = "", agent: str = ""
    ) -> list[Note]:
        want = set(normalize_tags(tags))
        out = []
        for note in self.all():
            if want and not want.issubset(note.tags):
                continue
            if owner and note.owner.lower() != owner.lower():
                continue
            if agent and note.agent.lower() != agent.lower():
                continue
            out.append(note)
        out.sort(key=lambda n: n.updated, reverse=True)
        return out

    def search(
        self,
        query: str,
        *,
        tags: list[str] | None = None,
        owner: str = "",
        agent: str = "",
    ) -> list[tuple[int, Note]]:
        """All query words must match (case-insensitive). Title hits rank higher."""
        words = [w for w in query.lower().split() if w]
        if not words:
            raise KBError("search needs at least one word")
        results = []
        for note in self.list(tags=tags, owner=owner, agent=agent):
            title = note.title.lower()
            hay = " ".join([title, note.content_text().lower(), " ".join(note.tags), note.id])
            if not all(w in hay for w in words):
                continue
            score = sum(3 for w in words if w in title)
            score += sum(2 for w in words if w in note.tags)
            score += sum(hay.count(w) for w in words)
            results.append((score, note))
        results.sort(key=lambda r: (-r[0], r[1].id))
        return results

    def edit(
        self,
        note_id: str,
        *,
        agent: str = "",
        title: str | None = None,
        body: str | None = None,
        append: str | None = None,
        data: Any = None,
        set_data: bool = False,
        add_tags: list[str] | None = None,
        remove_tags: list[str] | None = None,
        owner: str | None = None,
    ) -> tuple[Note, list[str], bool]:
        """Apply changes. Returns (note, pii_warnings, changed)."""
        old = self.get(note_id)
        new = Note(**{**old.to_dict(), "data": old.data, "body": old.body})
        if title is not None:
            new.title = title.strip() or old.title
        if owner is not None:
            new.owner = owner
        if old.kind == "md":
            if set_data:
                raise KBError("this is a Markdown note; use --body or --append")
            if body is not None:
                new.body = body.rstrip("\n")
            if append:
                new.body = (new.body + "\n" + append.rstrip("\n")).lstrip("\n")
        else:
            if body is not None or append:
                raise KBError("this is a JSON note; pass new JSON with --json")
            if set_data:
                new.data = data
        tags = set(new.tags) | set(normalize_tags(add_tags))
        tags -= set(normalize_tags(remove_tags))
        new.tags = sorted(tags)
        if new.serialize() == old.serialize():
            return old, [], False
        new.updated = utc_now()
        if agent:
            new.agent = agent
        warnings = self.check_content(new)
        version = len(self.history(note_id)) + 1
        self._log(
            note_id,
            {
                "at": new.updated,
                "agent": agent,
                "action": "edit",
                "version": version,
                "previous": old.to_dict(),
            },
        )
        atomic_write(self.notes_dir / f"{note_id}.{old.kind}", new.serialize())
        return new, warnings, True

    # ---- history -------------------------------------------------------------

    def _log(self, note_id: str, entry: dict[str, Any]) -> None:
        path = self.history_dir / f"{note_id}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n"
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def history(self, note_id: str) -> list[dict[str, Any]]:
        path = self.history_dir / f"{note_id}.jsonl"
        if not path.is_file():
            if not self.exists(note_id):
                raise KBError(f"no note {note_id!r}")
            return []
        entries = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                entries.append(json.loads(line))
        entries.sort(key=lambda e: (e.get("version", 0), e.get("at", "")))
        return entries

    def _get_version(self, note_id: str, version: int) -> Note:
        """Version 1 is the original; the newest version is the live file."""
        entries = self.history(note_id)
        if version < 1 or version > len(entries):
            raise KBError(f"note {note_id!r} has versions 1..{max(len(entries), 1)}")
        if version == len(entries):
            return self.get(note_id)
        # The edit that created version v+1 stored version v as "previous".
        for entry in entries:
            if entry.get("version") == version + 1 and "previous" in entry:
                prev = entry["previous"]
                return Note(**prev)
        raise KBError(f"version {version} of {note_id!r} is not in the history")

    # ---- health ----------------------------------------------------------------

    def verify(self) -> list[str]:
        """Return a list of problems (empty means healthy)."""
        problems: list[str] = []
        if not self.initialized:
            return [f"no knowledge base marker at {self.root / MARKER}"]
        seen: dict[str, str] = {}
        for path in sorted(self.notes_dir.iterdir()):
            if path.name.startswith(".tmp-"):
                problems.append(f"leftover temp file {path.name} (safe to delete)")
                continue
            kind = path.suffix.lstrip(".")
            if kind not in KINDS:
                continue
            if path.stem in seen:
                problems.append(f"{path.stem}: both .md and .json exist")
            seen[path.stem] = kind
            try:
                note = Note.parse(path.read_text(encoding="utf-8"), kind)
            except (ValueError, KBError) as exc:
                problems.append(f"{path.name}: cannot parse ({exc})")
                continue
            if note.id != path.stem:
                problems.append(f"{path.name}: id field says {note.id!r}")
            if find_secrets(note.title + "\n" + note.content_text()):
                problems.append(f"{path.name}: looks like it contains a secret")
            if not (self.history_dir / f"{path.stem}.jsonl").is_file():
                problems.append(f"{path.name}: no history file")
        for path in sorted(self.history_dir.glob("*.jsonl")):
            if path.stem not in seen:
                problems.append(f"history/{path.name}: no matching note")
            try:
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        json.loads(line)
            except ValueError:
                problems.append(f"history/{path.name}: has a damaged line")
        return problems
