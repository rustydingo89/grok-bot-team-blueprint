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

- **No real Grok API calls were made** while building this. No API key was used. The Grok
  backend is tested against recorded-shape fake responses only (request URL, model,
  headers, body shape, and parsing of `output` / `output_text` / `usage`). Run
  `offload --live` with your own key to try it for real.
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
