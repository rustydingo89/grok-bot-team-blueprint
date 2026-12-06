"""Command line interface: ``kb``.

Where the knowledge base lives, in order of precedence:
  --dir PATH, then $KB_DIR, then ./kb-data

Who is writing:
  --agent NAME or $KB_AGENT    (the bot or person making the change)
  --owner NAME or $KB_OWNER    (who is responsible for the note)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from typing import Any

from . import __version__
from .store import KBError, Note, Store, slugify

DEFAULT_DIR = "kb-data"
MAX_BODY_BYTES = 1_000_000  # shared memory is for short notes, not documents


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _limit_body(text: str, source: str) -> str:
    if len(text.encode("utf-8")) > MAX_BODY_BYTES:
        raise KBError(
            f"{source} is over {MAX_BODY_BYTES // 1000} KB. Keep big documents in your file "
            "storage and put a short summary plus a link in the kb."
        )
    return text


def _read_body(args: argparse.Namespace, stdin: Any) -> str | None:
    if getattr(args, "body", None) is not None:
        return _limit_body(args.body, "--body")
    if getattr(args, "file", None):
        if args.file == "-":
            return _limit_body(stdin.read(MAX_BODY_BYTES + 1), "stdin")
        try:
            with open(args.file, "rb") as fh:
                raw = fh.read(MAX_BODY_BYTES + 1)
        except IsADirectoryError:
            raise KBError(f"{args.file} is a folder, not a file") from None
        except OSError as exc:
            raise KBError(f"cannot read {args.file}: {exc.strerror or exc}") from None
        if len(raw) > MAX_BODY_BYTES:
            _limit_body(raw.decode("utf-8", "replace"), args.file)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            raise KBError(f"{args.file} is not UTF-8 text (is it a binary file?)") from None
    return None


def _parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError as exc:
        raise KBError(f"not valid JSON: {exc}") from exc


def _fmt_row(note: Note) -> str:
    tags = ",".join(note.tags) or "-"
    who = note.owner or "-"
    return f"{note.id:<32} {note.kind:<4} {note.updated[:10]:<10} {who:<14} {tags:<24} {note.title}"


def _print_note(note: Note, out: Any, as_json: bool) -> None:
    if as_json:
        out.write(json.dumps(note.to_dict(), indent=2, ensure_ascii=False) + "\n")
        return
    out.write(f"# {note.title}\n")
    out.write(
        f"id: {note.id} | kind: {note.kind} | tags: {', '.join(note.tags) or '-'}\n"
        f"owner: {note.owner or '-'} | last agent: {note.agent or '-'} | "
        f"updated: {note.updated}\n\n"
    )
    if note.kind == "json":
        out.write(json.dumps(note.data, indent=2, ensure_ascii=False) + "\n")
    else:
        out.write(note.body + "\n")


def _warn(warnings: list[str], err: Any) -> None:
    if warnings:
        err.write(
            "warning: note may contain personal data ("
            + ", ".join(warnings)
            + "). Keep customer data in your system of record, not shared memory.\n"
        )


def _git(root: str, *argv: str) -> subprocess.CompletedProcess[str]:
    git = shutil.which("git")
    if not git:
        raise KBError("git is not installed")
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        [git, "-C", root, *argv], capture_output=True, text=True, check=False
    )


def _git_failure(what: str, res: subprocess.CompletedProcess[str], root: str) -> KBError:
    text = (res.stderr or res.stdout).strip()
    if "Author identity unknown" in text or "Please tell me who you are" in text:
        return KBError(
            f"{what} failed: git doesn't know who is committing. Set it once for this folder:\n"
            f'  git -C {root} config user.name "Team KB"\n'
            f"  git -C {root} config user.email kb@example.invalid\n"
            "(or set them globally with git config --global), then run the command again"
        )
    return KBError(f"{what} failed: " + (text.splitlines() or ["(no output)"])[-1])


def _git_identity_ok(root: str) -> bool:
    """True when git can commit here (config or GIT_* env vars give a name and email)."""
    return all(
        _git(root, "var", ident).returncode == 0
        for ident in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT")
    )


def cmd_sync(store: Store, args: argparse.Namespace, out: Any) -> int:
    root = str(store.root)
    probe = _git(root, "rev-parse", "--is-inside-work-tree")
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        raise KBError(
            f"{root} is not a git repository. Run `git init` there (and add a private "
            "remote) or point KB_DIR at a synced folder; sync is then automatic."
        )
    _git(root, "add", "-A", ".")
    status = _git(root, "status", "--porcelain", "--", ".")
    if status.stdout.strip():
        msg = args.message or f"kb: sync by {args.agent or 'unknown agent'}"
        res = _git(root, "commit", "-q", "-m", msg, "--", ".")
        if res.returncode != 0:
            raise _git_failure("git commit", res, root)
        out.write("committed local changes\n")
    else:
        out.write("nothing new to commit\n")
    remote = _git(root, "remote")
    if not remote.stdout.strip() or args.no_push:
        out.write("no remote configured; committed locally only\n" if not args.no_push else "")
        return 0
    name = remote.stdout.split()[0]
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    if _git(root, "ls-remote", "--exit-code", "--heads", name, branch).returncode == 0:
        pull = _git(root, "pull", "-q", "--rebase", name, branch)
        if pull.returncode != 0:
            raise _git_failure("git pull --rebase", pull, root)
    push = _git(root, "push", "-q", "-u", name, f"HEAD:{branch}")
    if push.returncode != 0:
        raise _git_failure("git push", push, root)
    out.write("pulled and pushed\n")
    return 0


def cmd_init_git(store: Store) -> str:
    root = str(store.root)
    probe = _git(root, "rev-parse", "--is-inside-work-tree")
    if probe.returncode == 0 and probe.stdout.strip() == "true":
        return "already inside a git repo; `kb sync` will use it"
    res = _git(root, "init", "-q")
    if res.returncode != 0:
        raise KBError("git init failed: " + (res.stderr or res.stdout).strip())
    _git(root, "add", "-A", ".")
    if not _git_identity_ok(root):
        return (
            "git repo created. Before `kb sync` can commit, tell git who is committing:\n"
            f'  git -C {root} config user.name "Team KB"\n'
            f"  git -C {root} config user.email kb@example.invalid"
        )
    commit = _git(root, "commit", "-q", "-m", "kb: init")
    if commit.returncode != 0:
        raise _git_failure("first commit", commit, root)
    return (
        "git repo created and first commit made. Add a PRIVATE remote with "
        "`git -C <dir> remote add origin <url>`, then `kb sync` pushes to it"
    )


def cmd_doctor(store: Store, args: argparse.Namespace, out: Any) -> int:
    """Check the setup and print OK / WARN / FAIL lines with a fix for each."""
    fails = 0

    def line(level: str, text: str) -> None:
        nonlocal fails
        fails += level == "FAIL"
        out.write(f"{level:<4}  {text}\n")

    py = sys.version_info
    line(
        "OK" if py >= (3, 9) else "FAIL",
        f"Python {py.major}.{py.minor}" + ("" if py >= (3, 9) else " (need 3.9 or newer)"),
    )
    if args.dir_source == "default":
        line("WARN", "KB_DIR is not set; using ./kb-data. Fix: export KB_DIR=~/team-kb")
    else:
        line("OK", f"knowledge base folder from {args.dir_source}: {store.root}")
    if not store.root.exists():
        line("FAIL", f"{store.root} does not exist. Fix: kb init")
    elif not store.initialized:
        line("FAIL", f"{store.root} is not a knowledge base yet. Fix: kb init")
    else:
        problems = store.verify()
        n = sum(1 for f in store.notes_dir.glob("*.*") if f.suffix in (".md", ".json"))
        if problems:
            line("FAIL", f"{len(problems)} problem(s) in {n} notes. Details: kb verify")
        else:
            line("OK", f"{n} notes, all readable, each with history")
        probe = _git(str(store.root), "rev-parse", "--is-inside-work-tree") if _has_git() else None
        if probe is None:
            line("WARN", "git is not installed; `kb sync` needs it")
        elif probe.returncode != 0:
            line("WARN", "folder is not in a git repo, so it is not reset-safe. Fix: kb init --git")
        else:
            if not _git_identity_ok(str(store.root)):
                line(
                    "FAIL",
                    "git user.name/user.email not set, so `kb sync` can't commit. Fix: "
                    f'git -C {store.root} config user.name "Team KB" && '
                    f"git -C {store.root} config user.email kb@example.invalid",
                )
            remote = _git(str(store.root), "remote").stdout.strip()
            if remote:
                line("OK", f"git repo with remote {remote.split()[0]!r}; `kb sync` will push")
            else:
                line("WARN", "git repo has no remote. Fix: add a PRIVATE remote, then kb sync")
    if args.agent:
        line("OK", f"writing as agent {args.agent!r}")
    else:
        line("WARN", "KB_AGENT is not set; history will not say who changed notes")
    out.write("all good\n" if not fails else f"{fails} thing(s) to fix\n")
    return 1 if fails else 0


def _has_git() -> bool:
    return shutil.which("git") is not None


def _edit_in_editor(text: str) -> str:
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if not editor:
        raise KBError("nothing to change: pass --body, --file, --append or set $EDITOR")
    fd, path = tempfile.mkstemp(suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        subprocess.run([*editor.split(), path], check=True)  # noqa: S603
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    finally:
        os.unlink(path)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kb",
        description="Reset-safe shared knowledge base for a bot team (plain files, git-friendly).",
    )
    p.add_argument("--version", action="version", version=f"kb {__version__}")
    p.add_argument("--dir", help="knowledge base folder (default: $KB_DIR or ./kb-data)")
    p.add_argument("--agent", help="who is writing (default: $KB_AGENT)")
    sub = p.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("init", help="create a knowledge base folder")
    i.add_argument(
        "--git", action="store_true", help="also make the folder a git repo so `kb sync` works"
    )

    a = sub.add_parser("add", help="add a note")
    a.add_argument("title")
    src = a.add_mutually_exclusive_group()
    src.add_argument("--body", "-b", help="note text")
    src.add_argument("--file", "-f", help="read note text from a file ('-' for stdin)")
    a.add_argument("--json", action="store_true", help="store as a JSON note (body is JSON)")
    a.add_argument("--tag", "-t", action="append", default=[], help="tag (repeat or comma list)")
    a.add_argument("--owner", help="who owns this note (default: $KB_OWNER)")
    a.add_argument("--id", help="explicit id (default: slug of the title)")

    g = sub.add_parser("get", help="show a note")
    g.add_argument("id")
    g.add_argument("--version", type=int, help="show an older version (1 = original)")
    g.add_argument("--json", action="store_true", help="print as JSON")

    s = sub.add_parser("search", help="search notes (all words must match)")
    s.add_argument("query", nargs="+")
    s.add_argument("--tag", "-t", action="append", default=[])
    s.add_argument("--owner", default="")
    s.add_argument("--json", action="store_true")
    s.add_argument("--limit", type=_positive_int, default=20)

    lst = sub.add_parser("list", help="list notes, newest first")
    lst.add_argument("--tag", "-t", action="append", default=[])
    lst.add_argument("--owner", default="")
    lst.add_argument("--by", default="", help="only notes last written by this agent")
    lst.add_argument("--json", action="store_true")

    e = sub.add_parser("edit", help="change a note (keeps the old version in history)")
    e.add_argument("id")
    esrc = e.add_mutually_exclusive_group()
    esrc.add_argument("--body", "-b", help="replace the text")
    esrc.add_argument("--file", "-f", help="replace the text from a file ('-' for stdin)")
    esrc.add_argument("--append", "-a", help="append a line")
    esrc.add_argument("--json", dest="json_text", help="replace a JSON note's data")
    e.add_argument("--title")
    e.add_argument("--owner")
    e.add_argument("--add-tag", action="append", default=[])
    e.add_argument("--remove-tag", action="append", default=[])

    h = sub.add_parser("history", help="show who changed a note and when")
    h.add_argument("id")
    h.add_argument("--json", action="store_true")

    sub.add_parser("tags", help="list tags with counts")
    sub.add_parser("verify", help="check every note and history file")
    sub.add_parser("doctor", help="check your setup (folder, git, env) and explain any fixes")

    sy = sub.add_parser(
        "sync", help="git add/commit, then pull --rebase and push if a remote exists"
    )
    sy.add_argument("--message", "-m")
    sy.add_argument("--no-push", action="store_true")
    return p


def run(
    argv: list[str] | None = None, *, stdin: Any = None, out: Any = None, err: Any = None
) -> int:
    stdin = stdin or sys.stdin
    out = out or sys.stdout
    err = err or sys.stderr
    args = build_parser().parse_args(argv)
    args.agent = args.agent or os.environ.get("KB_AGENT", "")
    args.dir_source = (
        "--dir" if args.dir else ("$KB_DIR" if os.environ.get("KB_DIR") else "default")
    )
    root = os.path.expanduser(args.dir or os.environ.get("KB_DIR") or DEFAULT_DIR)
    store = Store(root)
    try:
        return _dispatch(store, args, stdin, out, err)
    except KBError as exc:
        msg = str(exc)
        if msg.startswith("no knowledge base at") and args.dir_source == "default":
            msg += (
                ". KB_DIR is not set, so kb looked in ./kb-data under the current folder;"
                " export KB_DIR=~/team-kb (or pass --dir) to use one fixed place"
            )
        err.write(f"kb: {msg}\n")
        return 1
    except OSError as exc:
        where = f" ({exc.filename})" if getattr(exc, "filename", None) else ""
        err.write(f"kb: {exc.strerror or exc}{where}\n")
        return 1


def _dispatch(store: Store, args: argparse.Namespace, stdin: Any, out: Any, err: Any) -> int:
    if args.cmd == "init":
        if store.root.exists() and not store.root.is_dir():
            raise KBError(f"{store.root} is a file, not a folder; pick another path")
        if store.root.is_dir() and not store.initialized and any(store.root.iterdir()):
            err.write(
                f"note: {store.root} already has other files in it; kb only uses its own "
                "notes/ and history/ folders and will not touch them\n"
            )
        created = store.init()
        out.write(("created" if created else "already exists:") + f" {store.root}\n")
        if args.git:
            out.write(cmd_init_git(store) + "\n")
        return 0

    if args.cmd == "doctor":
        return cmd_doctor(store, args, out)

    if args.cmd == "add":
        text = _read_body(args, stdin) or ""
        owner = args.owner if args.owner is not None else os.environ.get("KB_OWNER", "")
        kwargs: dict[str, Any] = {
            "tags": args.tag,
            "owner": owner,
            "agent": args.agent,
            "note_id": args.id,
        }
        if args.json:
            note, warnings = store.add(
                args.title, kind="json", data=_parse_json(text or "{}"), **kwargs
            )
        else:
            note, warnings = store.add(args.title, body=text, **kwargs)
        _warn(warnings, err)
        base = slugify(args.title)
        if not args.id and note.id != base and store.exists(base):
            err.write(
                f"note: a note with this title already exists as {base!r}; this one was saved "
                f"as {note.id!r}. Use `kb edit {base}` to change the existing note instead.\n"
            )
        out.write(f"added {note.id}\n")
        return 0

    if args.cmd == "get":
        _print_note(store.get(args.id, args.version), out, args.json)
        return 0

    if args.cmd == "search":
        hits = store.search(" ".join(args.query), tags=args.tag, owner=args.owner)[: args.limit]
        if args.json:
            out.write(json.dumps([{"score": s, **n.meta()} for s, n in hits], indent=2) + "\n")
        elif not hits:
            out.write("no matches\n")
        else:
            for _score, note in hits:
                out.write(_fmt_row(note) + "\n")
        return 0

    if args.cmd == "list":
        notes = store.list(tags=args.tag, owner=args.owner, agent=args.by)
        if args.json:
            out.write(json.dumps([n.meta() for n in notes], indent=2) + "\n")
        elif not notes:
            out.write("no notes\n")
        else:
            for note in notes:
                out.write(_fmt_row(note) + "\n")
        return 0

    if args.cmd == "edit":
        body = _read_body(args, stdin)
        set_data = args.json_text is not None
        nothing = (
            body is None
            and args.append is None
            and not set_data
            and args.title is None
            and args.owner is None
            and not args.add_tag
            and not args.remove_tag
        )
        if nothing:
            current = store.get(args.id)
            if current.kind == "json":
                edited = _edit_in_editor(json.dumps(current.data, indent=2) + "\n")
                set_data, args.json_text = True, edited
            else:
                body = _edit_in_editor(current.body + "\n")
        note, warnings, changed = store.edit(
            args.id,
            agent=args.agent,
            title=args.title,
            body=body,
            append=args.append,
            data=_parse_json(args.json_text) if set_data else None,
            set_data=set_data,
            add_tags=args.add_tag,
            remove_tags=args.remove_tag,
            owner=args.owner,
        )
        _warn(warnings, err)
        out.write(f"{'updated' if changed else 'no change to'} {note.id}\n")
        return 0

    if args.cmd == "history":
        entries = store.history(args.id)
        if args.json:
            out.write(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
            return 0
        for entry in entries:
            who = entry.get("agent") or "-"
            out.write(
                f"v{entry.get('version')}  {entry.get('at')}  {entry.get('action'):<5} by {who}\n"
            )
        return 0

    if args.cmd == "tags":
        counts = Counter(tag for note in store.all() for tag in note.tags)
        for tag, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
            out.write(f"{n:>4}  {tag}\n")
        return 0

    if args.cmd == "verify":
        problems = store.verify()
        if not problems:
            out.write(f"ok: {len(store.all())} notes, no problems\n")
            return 0
        for problem in problems:
            out.write(f"problem: {problem}\n")
        return 2

    if args.cmd == "sync":
        store.require()
        return cmd_sync(store, args, out)

    raise KBError(f"unknown command {args.cmd}")  # pragma: no cover


def main() -> None:  # pragma: no cover
    sys.exit(run())


if __name__ == "__main__":  # pragma: no cover
    main()
