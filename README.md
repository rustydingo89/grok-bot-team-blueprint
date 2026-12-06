# grok-bot-team-blueprint

[![CI](https://github.com/rustydingo89/grok-bot-team-blueprint/actions/workflows/ci.yml/badge.svg)](https://github.com/rustydingo89/grok-bot-team-blueprint/actions/workflows/ci.yml)

**A playbook and starter kit for running a small business with a team of Grok Bots,
without losing control of it.**

One chief of staff that batches decisions for the owner. Specialists that each own one
job. Clear rules for what needs the owner's yes. A shared memory that survives a machine
reset. Routines that know when to stay quiet. And a harness that tells you which cheap
checks a free local model can take over.

![kb demo](demo/kb.png)

## What's inside

| Part | What it is |
|------|------------|
| [**Start here**](docs/00-start-here.md) | Your first hour, step by step, with the expected output at each checkpoint |
| [**Playbook**](docs/README.md) | Nine short chapters: roles, chain of command and approvals, safety rules, bot profiles, handoffs and escalation, shared memory, routines, local-model offload, a one-week rollout |
| [**Templates**](templates/) | A one-page bot profile template, nine filled-in example profiles, handoff and decision-batch templates |
| [**Routines**](routines/) | Paste-ready prompts: daily digest, inbox triage, stock or price watch, invoice follow-up, weekly review. Each says when to report nothing |
| [**`kb`**](docs/06-shared-knowledge-base.md) | A reset-safe shared knowledge base CLI. Plain Markdown and JSON files in one git-friendly folder, with tags, owner and agent fields, full history, a refusal to store secrets, and `kb doctor` |
| [**`offload`**](docs/08-local-model-offload.md) | A side-by-side harness: send cheap checks (classify an email, has-this-changed, extract fields) to a local Ollama-compatible model and/or Grok, and get accuracy, agreement, latency and cost. Live mode has timeouts, retries, a spend cap and `--check` |
| [`tools/privacy_check.py`](tools/privacy_check.py) | A pre-publish check for secrets, your private terms, emails and phone numbers |

Everything is generic. The examples follow **Cog & Crank Cycles**, a fictional two-person
bike shop.

## The rules in 30 seconds

1. **The owner approves anything that leaves the building, costs money, or can't be
   undone:** sends, publishing, spending, destructive steps.
2. **A relay is not approval.** "The owner said yes" from another bot means do the
   reversible work, then get the yes from the owner, unless the owner granted a written,
   narrow, expiring delegation.
3. **Specialists bring questions to the chief of staff first.** The owner gets one batched
   list, not nine bots pinging.
4. **Drafts, not sends. Secrets in env or a vault. Staging bots never touch live. Customer
   data stays out of shared memory.**

Full detail: [chain of command](docs/02-chain-of-command.md) and
[safety rules](docs/03-safety-rules.md).

## Start here: your first hour

New to this? Follow **[Start here: your first hour](docs/00-start-here.md)**. Six steps,
each with a checkpoint showing the output you should see: install, build a git-backed team
knowledge base, read the three rules chapters, write your Chief of Staff profile, schedule
the daily digest, and read your first offload report. No keys and no cost needed.

## Quick start

Python 3.9+ and git. No runtime dependencies.

```bash
git clone https://github.com/rustydingo89/grok-bot-team-blueprint.git
cd grok-bot-team-blueprint
python3 -m venv .venv && source .venv/bin/activate
pip install -e .            # installs the `kb` and `offload` commands

export KB_DIR=~/team-kb KB_AGENT=chief
kb init --git               # a knowledge base folder that is also a git repo
kb add "Return policy" -t policy --owner chief -b "30 days with receipt."
kb search return
kb edit return-policy -a "Store credit only after 30 days."
kb history return-policy
kb doctor                   # checks folder, git and env, and prints a fix for each problem

offload                     # mock mode: no network, no keys, no cost
offload --check             # free: is live mode ready?
```

Make the knowledge base reset-safe by adding a **private** remote
(`git -C ~/team-kb remote add origin <url>`) and running `kb sync` (or let a routine do it).
A fresh machine gets everything back with `git clone`.

### Trying real models

```bash
# Local model (free): any Ollama-compatible endpoint
ollama pull llama3.2
offload --live --backend local

# Grok: costs money, so get the owner's OK and a budget first
export XAI_API_KEY=...       # from your env or vault, never committed
offload --check              # free: key accepted? model available?
offload --live --backend grok --limit 3   # a fraction of a cent
offload --live --budget 0.25              # all fixtures, both backends, hard spend cap
```

`offload` never calls a real backend without `--live`. Live mode uses
`grok-4.20-non-reasoning` by default (the cheapest current xAI text model), times out each
call after 30 s, retries network errors, 429s and 5xx with backoff, stops after a rejected
key or unknown model, refuses to start if its cost estimate is over `--budget` (default
$0.50), and stops calling when actual spend reaches it. The Grok cost column is what the
API reports it charged. No key? It falls back to mock with a note telling you how to fix it.

A real run of the 16 bundled fixtures: **Grok 14/16 correct, 4,778 tokens, $0.0023**
(details in [BUILT-WITH-GROK.md](BUILT-WITH-GROK.md)).

![offload demo](demo/offload.png)

## Troubleshooting

Run `kb doctor` and `offload --check` first; both are free and print a fix for each problem.
The most common snags:

- **`externally-managed-environment` on install:** use the venv shown above.
- **`kb: command not found`:** activate the venv again (`source .venv/bin/activate`).
- **`kb: no knowledge base at kb-data`:** `KB_DIR` isn't set in this terminal; export it.
- **`kb sync` says git doesn't know who is committing:** run the two `git config` lines it
  prints.
- **`HTTP 401: xAI rejected the API key`:** re-copy the key without quotes or spaces.

Everything else, with fixes: [docs/troubleshooting.md](docs/troubleshooting.md).

## Demo

[`demo/demo.sh`](demo/demo.sh) runs the whole thing offline. Its real output is in
[`demo/demo.txt`](demo/demo.txt), rendered as [`demo/demo.gif`](demo/demo.gif) and the two
screenshots above.

## Development

```bash
pip install -e '.[dev]'
ruff check . && ruff format --check .
pytest --cov=teamkb --cov=offload
python tools/privacy_check.py      # add your own terms to an untracked .privacy-terms
```

Tests never touch the network or a real key: every HTTP call goes through a fake
transport, and an autouse fixture removes `XAI_API_KEY` from the test environment. To
regenerate the demo output and images: `pip install pillow`, then
`DEMO_WORK=/tmp/demo bash demo/demo.sh > demo/demo.txt && python tools/render_terminal.py`.

CI lives in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Roadmap

What's next, and what shipped each week: [ROADMAP.md](ROADMAP.md). Fixes and features land weekly with tests.

## Built with Grok

A Grok Bot agent wrote this project: the playbook, the code, the tests and the demo. The
offload harness has been run live against the xAI API. See
[BUILT-WITH-GROK.md](BUILT-WITH-GROK.md) for what was built how, what was tested live, the
token counts and the exact cost.

## License

[MIT](LICENSE)
