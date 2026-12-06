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
| [**Playbook**](docs/README.md) | Nine short chapters: roles, chain of command and approvals, safety rules, bot profiles, handoffs and escalation, shared memory, routines, local-model offload, a one-week rollout |
| [**Templates**](templates/) | A one-page bot profile template, nine filled-in example profiles, handoff and decision-batch templates |
| [**Routines**](routines/) | Paste-ready prompts: daily digest, inbox triage, stock or price watch, invoice follow-up, weekly review. Each says when to report nothing |
| [**`kb`**](docs/06-shared-knowledge-base.md) | A reset-safe shared knowledge base CLI. Plain Markdown and JSON files in one git-friendly folder, with tags, owner and agent fields, full history, and a refusal to store secrets |
| [**`offload`**](docs/08-local-model-offload.md) | A side-by-side harness: send cheap checks (classify an email, has-this-changed, extract fields) to a local Ollama-compatible model and/or Grok, and get agreement, latency and estimated cost |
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

## Quick start

Python 3.9+, no runtime dependencies.

```bash
git clone <this repo> && cd grok-bot-team-blueprint
pip install -e .            # installs the `kb` and `offload` commands

export KB_DIR=~/team-kb KB_AGENT=chief
kb init
kb add "Return policy" -t policy --owner chief -b "30 days with receipt."
kb search return
kb edit return-policy -a "Store credit only after 30 days."
kb history return-policy

offload                     # mock mode: no network, no keys, no cost
```

Make the knowledge base reset-safe by putting `KB_DIR` in a private git repo and running
`kb sync` (or let a routine do it). A fresh machine gets everything back with `git clone`.

### Trying real models

```bash
# Local model (free): any Ollama-compatible endpoint
ollama pull llama3.2
offload --live --backend local

# Grok: costs money, so get the owner's OK and a budget first
export XAI_API_KEY=...       # from your env or vault, never committed
offload --live --price grok=<input>,<output>   # your current USD per 1M token rates
```

`offload` never calls a real backend without `--live`.

![offload demo](demo/offload.png)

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

CI lives in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Built with Grok

This project was built with Grok, and no real Grok API calls were made while building it.
See [BUILT-WITH-GROK.md](BUILT-WITH-GROK.md) for what that means and what was and wasn't
tested.

## License

[MIT](LICENSE)
