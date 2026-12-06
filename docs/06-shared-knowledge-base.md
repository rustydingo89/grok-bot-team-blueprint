# 6. Shared knowledge base (`kb`)

Bots forget. Chat histories get compacted, machines get replaced, and a new bot joins
with nothing. The team needs a memory that is **plain files in one folder**, so it
survives all of that and can be read by any bot or human.

`kb` is a small, dependency-free Python CLI for that folder.

## Why plain files

- **Reset-safe.** Keep the folder in a git repo with a private remote, or in a synced
  folder. A fresh machine gets everything back with one `git clone`.
- **Reviewable.** Every note is a Markdown or JSON file; every change is a git diff.
- **Tool-agnostic.** Any bot that can read a file can read the knowledge base, even
  without `kb` installed.
- **Atomic.** `kb` writes to a temp file and renames it, so a crash never leaves half a note.

## Commands

```text
kb init                                   create the folder layout
kb init --git                             ...and make it a git repo so `kb sync` works
kb doctor                                 check folder, git, KB_DIR/KB_AGENT; prints fixes
kb add "Return policy" -b "30 days..." -t policy --owner chief
kb add "Reorder points" --json -b '{"tubes-700c": 12}' -t stock
kb get return-policy                      show a note
kb get return-policy --version 1          show an older version
kb search return window                   all words must match; title hits rank first
kb list --tag stock --owner stock         filter by tag, owner, or --by last agent
kb edit return-policy -a "Store credit only after 30 days"
kb edit reorder-points --json '{"tubes-700c": 16}'
kb history return-policy                  who changed it, and when
kb tags                                   tags with counts
kb verify                                 check every note and history file
kb sync                                   git commit, pull --rebase, push
```

Set `KB_DIR` to the folder, and `KB_AGENT` to the bot's name in each bot's environment,
so every change is attributed. `KB_DIR` may start with `~`.

Guard rails: notes over 1 MB are refused (store the document elsewhere and put a summary
and link in the kb), binary files are refused, adding a second note with an existing title
warns you and points at `kb edit`, and every error is one `kb: ...` line, never a traceback.

## Folder layout

```text
kb-data/
  .kb                       marker
  .gitattributes            history files merge as a union
  notes/return-policy.md    front matter + Markdown body
  notes/reorder-points.json metadata + "data"
  history/return-policy.jsonl  one line per change, with the previous version
```

## What goes in, what stays out

| Put in the kb | Keep out of the kb |
|---------------|--------------------|
| Policies (returns, warranty, service pricing) | Customer names, phones, emails, addresses |
| Supplier terms and contacts' *roles* ("parts supplier, order cutoff 2 PM") | API keys, passwords, tokens (`kb` refuses these) |
| Decisions and standing delegations, with date and who granted them | Card numbers, bank details |
| How-tos and checklists | Anything copied from a customer's message |
| Reorder points, price rules, routine schedules | Draft content waiting for approval (keep drafts in the app) |

## Conventions that keep it useful

- **One owner per note.** The owner field names the role responsible for keeping it true.
- **Tags by area:** `policy`, `stock`, `pricing`, `vendor`, `approvals`, `howto`, `routine`.
- **Decisions are notes.** "Owner decided 2026-03-02: no price matching online retailers."
  Bots check decisions before asking the same question twice.
- **`kb verify` in a routine.** Run it daily; it catches damaged files and stray temp files.
- **`kb sync` after writes.** Or let a routine run it hourly.

## Many bots, one folder

- Each bot works in its own clone (or the same synced folder) and runs `kb sync`.
- Notes are one file each, so two bots editing different notes never conflict.
- History files use git's `union` merge, so concurrent edits to one note keep both log
  lines. If two bots edit the *same note body* at once, git reports a conflict, and the
  note's owner resolves it.
