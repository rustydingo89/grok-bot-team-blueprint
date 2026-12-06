# Changelog

## 0.2.1 (2026-12-06)

**Fixed**
- `offload` extract checks: number-only IDs such as `Invoice no. 5521` were compared and
  reported as `5521.0`, and IDs with leading zeros lost them. Fields that hold identifiers
  (`invoice_number`, `po_number`, `sku`, `*_id`, ...) now compare as text; amount-like
  fields (`amount`, `total`, `price`, ...) still compare as rounded numbers. A model that
  answers an ID as a JSON number still matches.

**Tests**
- New offline end-to-end test of the local (Ollama-compatible) path: a stand-in server on
  127.0.0.1 answers `/api/tags` and `/api/chat`, so the real HTTP transport, request body
  and reply parsing run in CI without Ollama.

## 0.2.0 (2026-12-06)

A newcomer can now go from clone to a working setup in about an hour, and live Grok mode
has been run for real.

**New**
- [Start here: your first hour](docs/00-start-here.md): six steps with a checkpoint and the
  expected output at each one.
- [Troubleshooting](docs/troubleshooting.md): every error message `kb` and `offload` print,
  with its cause and fix. Short version in the README.
- `kb doctor`: checks Python, `KB_DIR`, the folder, every note, git, git identity, the
  remote and `KB_AGENT`, and prints a fix for each problem.
- `kb init --git`: creates the knowledge base as a git repo so `kb sync` works at once.
- `offload --check`: free setup check (fixtures, key set, API reachable and key accepted,
  model available, local endpoint). Never prints the key.
- `offload` live mode: per-call `--timeout` (30 s), `--retries` (2) with exponential
  backoff on network errors, 408/409/429 and 5xx, a `--budget` spend cap (default $0.50)
  checked before the run and enforced during it, `--limit N`, and a stop after a rejected
  key or unknown model instead of failing every case.
- Live Grok rows use the cost the API reports per call (`cost_in_usd_ticks`), so the cost
  column is real.

**Changed**
- Default Grok model is now `grok-4.20-non-reasoning`, the cheapest current xAI text
  model; `grok-4.7` still works with `--grok-model`.
- Default rates are December 2026 list prices ($1.25 / $2.50 per 1M tokens) instead of
  placeholder rates.
- README quick start: real clone URL, a virtual environment, `kb init --git`, `kb doctor`.
- Reports say `PARTLY MOCK` when only some backends are simulated, list each distinct
  error, and size the backend column to fit long model names.

**Fixed**
- `kb add -f` with a missing, binary, folder or huge file (or reading from an endless
  stream) crashed or hung; it now gives a one-line error. Bodies over 1 MB are refused.
- Any other file-system error in `kb` printed a traceback; it is now one `kb:` line.
- `kb init` on a path that is a file crashed.
- `kb sync` on a fresh machine dumped git's long identity message; it now prints the two
  commands to run.
- "No knowledge base" now explains that `KB_DIR` isn't set when kb fell back to
  `./kb-data`. `KB_DIR=~/...` is expanded.
- Adding a note whose title already exists now warns and points at `kb edit`.
- `kb search --limit` rejects 0, negatives and non-numbers.
- `offload --json` to an unwritable path printed a traceback.
- `offload --backend X` without `--live` was silently ignored; it now says so.
- A non-JSON 200 reply no longer crashes the transport.
- API error text is scrubbed of anything key-shaped and of account ids.
- The mock-local invoice extractor read the word "invoice" as the invoice number.

## 0.1.0 (2026-12-06)

- Playbook: roles, chain of command and approvals, safety rules, bot profiles, handoffs and
  escalation, shared knowledge base, routines, local-model offload, one-week rollout.
- Templates: profile template, nine example profiles, handoff and decision-batch templates.
- Routine prompts: daily digest, inbox triage, stock or price watch, invoice follow-up,
  weekly review, each with "stay quiet when" rules.
- `kb`: reset-safe shared knowledge base CLI (add, get, search, list, edit, history, tags,
  verify, sync); refuses secrets, warns on personal data.
- `offload`: side-by-side harness for a local Ollama-compatible model and the Grok API, with
  mock mode, agreement, latency and estimated-cost reporting.
- `tools/privacy_check.py`: pre-publish check for secrets, private terms, emails and phones.
