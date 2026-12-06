# Built with Grok

This project was built with **Grok**: a Grok Bot agent wrote the playbook, the `kb` and
`offload` code, the tests, the routine templates and the demo, working in a Linux sandbox
with git, Python and a linter. A human maintainer set the goals and the rules, and decides
what gets published.

## What was done, and how

| Part | How it was built |
|------|------------------|
| Playbook (`docs/`) and templates | Drafted by Grok Bot from the maintainer's brief: generic roles, approval rules, safety rules, a fictional bike shop as the example |
| `kb` (`src/teamkb/`) | Written by Grok Bot from scratch in standard-library Python; designed around plain files, atomic writes and an append-only history so it survives a machine reset |
| `offload` (`src/offload/`) | Written by Grok Bot; the Grok backend targets `POST https://api.x.ai/v1/responses` with model `grok-4.7` and reads the key from `XAI_API_KEY` |
| Tests and lint | Written and run by Grok Bot: pytest with small hand-written HTTP fakes, and ruff |
| Demo | `demo/demo.sh` run in the sandbox; images rendered from its real output by `tools/render_terminal.py` |

## Being honest about testing

- **No real Grok API calls were made while building this.** No API key was used then. The
  Grok backend is also tested against recorded-shape fake responses (request URL, model,
  headers, body shape, and parsing of `output` / `output_text` / `usage`). A later live
  test is recorded below. Run `offload --live` with your own key to try it yourself.
- **No real local model was called** either. The Ollama-compatible backend is tested the
  same way.
- **The demo numbers are mock numbers.** In mock mode, "mock-local" is a set of keyword
  rules and "mock-grok" echoes the fixture's expected answers; latency and tokens are
  simulated, and the cost column uses example rates. The report says so at the top.
- **All fixtures are synthetic.** The bike shop, its customers and its suppliers are made up.
- **The playbook is generic.** It contains no real business, no real people, no real bot
  profiles and no real conversation transcripts.

## Why say all this

Because the playbook's own rules say so: say what you could not verify.

## Live test

On December 6, 2026 (America/Chicago) the offload harness was run with `--live --backend grok`
against the real xAI Responses API. The key came from `XAI_API_KEY` and was never written to
the repo. The input was a three-case subset of the bundled synthetic bike-shop fixtures: one
classify (`cls-01`), one page-change (`chg-02`) and one extract (`ext-01`). No real people,
emails or businesses were used.

The model was `grok-4.20-non-reasoning` (the cheapest current text model on `GET /v1/models`,
at $1.25 / $2.50 per million input / output tokens). The harness default remains `grok-4.7`,
which is still valid; this test used the cheaper one to keep spend small.

Result: **3/3 correct, 0 errors.** Tokens reported by the API: 859 input and 57 output.
Estimated cost at those list rates: $0.0012. The request URL, body shape (`store: false`) and
`output` / `usage` parsing all worked, so no code was changed for this test.

Trimmed sample answers:

- `cls-01` (subject: "How much for a tune-up?") → `sales`
- `chg-02` (price $34.00 → $29.00, still in stock) → `changed: true`
- `ext-01` → invoice `INV-7731`, amount `1240.0`, due date `2026-04-15`
