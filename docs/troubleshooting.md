# Troubleshooting

Every `kb` error is one line starting with `kb:` and every `offload` error starts with
`offload:` or appears under `errors:` in the report. Find yours below. When in doubt, run
the two health checks; both are free and print a fix for each problem:

```bash
kb doctor
offload --check
```

## Installing

| You see | Why | Fix |
|---------|-----|-----|
| `error: externally-managed-environment` | Your system Python refuses global installs | Use a virtual env: `python3 -m venv .venv && source .venv/bin/activate && pip install -e .` |
| `kb: command not found` / `offload: command not found` | The venv isn't active in this terminal | `source .venv/bin/activate` from the repo folder |
| `requires a different Python` | Python older than 3.9 | Install Python 3.9+ and recreate the venv |

## `kb`

| You see | Why | Fix |
|---------|-----|-----|
| `kb: no knowledge base at kb-data (run kb init first). KB_DIR is not set...` | `KB_DIR` isn't set in this terminal, so kb looked in `./kb-data` | `export KB_DIR=~/team-kb` (put it in your shell profile and in each bot's env) |
| `kb: no knowledge base at /path` | Wrong folder, or never initialized | Check the path; `kb init` |
| `kb: ... is a file, not a folder` | `KB_DIR` points at a file | Point it at a folder |
| `kb: refused: note looks like it contains a secret` | The text matched a key, token or `password: ...` pattern | Keep secrets in env vars or a vault. Store *where* the secret lives, not the secret |
| `warning: note may contain personal data` | An email, phone or card-like number | The note is saved, but customer data belongs in your system of record. Edit it out if it's a customer's |
| `note: a note with this title already exists as 'x'` | You added instead of editing | `kb edit x ...`, and delete the duplicate file under `notes/` if you don't want it |
| `kb: cannot read FILE` / `is not UTF-8 text` / `is over 1000 KB` | `-f` points at a missing, binary or huge file | Use a text file; store big documents elsewhere and put a summary plus link in the kb |
| `kb: nothing to change: pass --body, --file, --append or set $EDITOR` | `kb edit ID` with no change flags | Pass a flag, or `export EDITOR=nano` |
| `kb: ... is not a git repository` (on `kb sync`) | The folder isn't in git yet | `kb init --git` |
| `kb: git commit failed: git doesn't know who is committing` | Fresh machine, no git identity | Run the two `git config` lines it prints |
| `kb: git push failed` / `git pull --rebase failed` | No access to the remote, or a conflict | Check the remote URL and credentials; for a conflict, resolve in the folder with git, then `kb sync` again |
| `problem: ...` from `kb verify` | A note or history file was hand-edited or damaged | The message names the file; restore it from git (`git -C $KB_DIR checkout -- notes/<file>`) |

## `offload`

| You see | Why | Fix |
|---------|-----|-----|
| `note: XAI_API_KEY is not set, so Grok runs as mock-grok` | `--live` without a key | Fine for trying it. For real calls, export `XAI_API_KEY` from your vault |
| `note: --backend only applies with --live` | You asked for a backend in mock mode | Add `--live` (costs money for Grok) |
| `note: no local model answered at http://localhost:11434` | Ollama isn't running | `ollama serve` and `ollama pull llama3.2`, or `--local-url` for another server |
| `HTTP 401: xAI rejected the API key` | Wrong, revoked or mangled key | Re-copy the key with no quotes or spaces; `offload --check` confirms it. offload stops after the first rejection so it doesn't fail every case |
| `HTTP 404: model 'x' was not accepted` | Model name typo or no access | `offload --check` lists your models; pass `--grok-model` |
| `HTTP 429: rate limited or out of credits` | Too many requests, or the team is out of credit | Wait a minute; check credits and limits in the xAI console. offload already retried with backoff |
| `cannot reach https://api.x.ai/...` | No network, proxy, or timeout | Check connectivity; raise `--timeout` |
| `offload: the estimate is over --budget` | The run might cost more than the budget | `--limit N` to run fewer cases, or raise `--budget` with the owner's OK |
| `skipped: budget $X reached` | Actual spend hit `--budget` mid-run | Same as above |
| `offload: cannot load fixtures: f.jsonl:3: ...` | A bad line in your fixture file | The message names the line; see the fixture format in [chapter 8](08-local-model-offload.md) |
| `offload: no cases to run` | `--task`/`--limit` filtered everything out | Loosen the filters |
| exit code 2 | Every call to a live backend failed | Read the `errors:` section of the report |

## Still stuck?

Open an issue with the command you ran and its output. Run `kb doctor` and
`offload --check` first and include their output. They never print your key. Remove any
business data before posting.
