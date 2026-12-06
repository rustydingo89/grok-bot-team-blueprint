# Built with Grok

This project was built with **Grok**: a Grok Bot agent wrote the playbook, the `kb` and
`offload` code, the tests, the routine templates, the first-hour guide and the demo,
working in a Linux sandbox with git, Python and a linter. A human maintainer set the goals
and the rules, and decides what gets published.

## What was done, and how

| Part | How it was built |
|------|------------------|
| Playbook (`docs/`) and templates | Drafted by Grok Bot from the maintainer's brief: generic roles, approval rules, safety rules, a fictional bike shop as the example |
| First-hour guide and troubleshooting (0.2.0) | Grok Bot walked through the README as a newcomer on a fresh clone and a clean virtual environment, fixed every snag it hit, and wrote down the real output at each checkpoint |
| `kb` (`src/teamkb/`) | Written by Grok Bot from scratch in standard-library Python; designed around plain files, atomic writes and an append-only history so it survives a machine reset |
| `offload` (`src/offload/`) | Written by Grok Bot; the Grok backend calls `POST https://api.x.ai/v1/responses` (default model `grok-4.20-non-reasoning`) and reads the key only from `XAI_API_KEY` |
| Tests and lint | Written and run by Grok Bot: pytest with small hand-written HTTP fakes, and ruff. The suite never makes a network call and removes `XAI_API_KEY` from its environment, so CI needs no key |
| Weekly fixes (from December 7, 2026) | Grok Bot picks the top items from [ROADMAP.md](ROADMAP.md) each week, writes the fix and a regression test, and ships it; for example the number-only invoice ID fix |
| Demo | `demo/demo.sh` run in the sandbox; images rendered from its real output by `tools/render_terminal.py` |

## Live Grok runs

`offload` has been run live against the real xAI API. The key came from the environment
and was never printed, logged or written to the repo; error messages and reports redact
anything key-shaped. All inputs were the bundled synthetic Cog & Crank Cycles fixtures:
no real people, emails or businesses.

### December 6, 2026: version 0.2.0 (America/Chicago)

Model `grok-4.20-non-reasoning`. Costs are what the API reported it charged per call
(`usage.cost_in_usd_ticks`), not estimates.

| Run | Cases | Correct | Input tokens | Output tokens | Cost (API-reported) |
|-----|-------|---------|--------------|---------------|---------------------|
| `offload --live` (first run, during development) | 16 | 14/16 | 4,560 | 218 | $0.004095 |
| `offload --live` (final code, the run recorded here) | 16 | 14/16 | 4,560 | 218 | $0.002347 |
| `offload --live --backend grok --limit 3` (first-hour guide, step 6) | 3 | 3/3 | 842 | 18 | $0.000291 |
| `offload --check` (`GET /v1/models`) and two runs with a made-up model name to test the error path (HTTP 404) | - | - | 0 | 0 | $0 |
| **Total for 0.2.0** | | | **9,962** | **454** | **$0.006733** |

The second full run cost less than the first for the same tokens, most likely because the
API cached the repeated prompt prefix. Latency in the recorded run: median 439 ms, p90
635 ms.

The recorded report, with no local model installed (so the local side fell back to the
mock):

```text
PARTLY MOCK: mock-local simulated (no model called); the rest are live.

backend                       accuracy errors   p50 ms   p90 ms   tokens  est. cost
-----------------------------------------------------------------------------------
mock-local                       13/16      0      185      198     1778 $   0.0000
grok:grok-4.20-non-reasoning     14/16      0      439      635     4778 $   0.0023

agreement by task:
  mock-local vs grok:grok-4.20-non-reasoning: classify 7/8, changed 5/5, extract 3/3  (all 15/16)
```

Sample answers from the recorded run (normalized as the harness compares them):

- `cls-01` "How much for a tune-up?" → `sales` (expected `sales`)
- `cls-07` "Do you fix e-bike batteries...? Want to order a new one if it can't be fixed."
  → `support` (expected `support`; the keyword mock said `billing`)
- `ext-02` → `{"invoice_number": "j-0098", "amount": 386.4, "due_date": "2026-05-01"}`,
  all three fields correct

The two misses, reported as they happened. The fixtures were not changed to make Grok
look better:

- `cls-08`, an SEO agency pitch ("Reply to buy a plan at a special price"), expected
  `spam`, Grok said `sales`. This is a fair call either way, and a good example of a
  label your own business has to define.
- `chg-05`, "Sold out" → "Back next week, notify me", watching for price or stock
  changes, expected `false` (still not buyable), Grok said `true`. Also arguable.

The error paths were also tested live: an unknown model returned HTTP 404, `offload`
printed a clear message, skipped the remaining cases instead of failing each one, and
exited with code 2.

### December 6, 2026: version 0.1.0

A three-case run (`cls-01`, `chg-02`, `ext-01`) with `--live --backend grok` and model
`grok-4.20-non-reasoning`: 3/3 correct, 859 input and 57 output tokens, about $0.0012 at
list rates. The 0.1.0 code needed no changes for it.

## Being honest about testing

- **No real local model was called.** The Ollama-compatible backend is tested against
  recorded-shape fake responses, and (since the week of December 7, 2026) end to end over
  real HTTP against a small stand-in server on 127.0.0.1. That proves the request and reply
  plumbing, not how well any particular model answers. Live runs above used the mock in
  place of a local model.
- **The demo numbers are mock numbers.** In mock mode, "mock-local" is a set of keyword
  rules and "mock-grok" echoes the fixture's expected answers. Latency and tokens are
  simulated, and the cost column uses list rates. The report says so at the top.
- **Sixteen fixtures is a smoke test, not a benchmark.** The playbook itself says to use
  30-50 realistic fixtures of your own before you trust a number.
- **The one-hour figure is a reading budget.** The guide's commands run end to end in
  seconds on a fresh clone. The rest of the hour is reading three chapters and editing
  a profile, which was timed on paper, not with real newcomers.
- **All fixtures are synthetic.** The bike shop, its customers and its suppliers are made up.
- **The playbook is generic.** It contains no real business, no real people, no real bot
  profiles and no real conversation transcripts.

## Why say all this

Because the playbook's own rules say so: say what you could not verify.
