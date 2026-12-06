# 8. Local-model offload

Not every check needs a frontier model. "Is this email spam?" and "did this price change?"
run hundreds of times a week, and a small model on your own machine can often answer them
for free. The question is **which checks**, and the answer should come from data, not a
hunch.

`offload` is a small harness for getting that data.

## What it does

1. Loads a fixture set of checks (JSONL), each with an expected answer.
2. Runs every case through two or more backends:
   - a **local model** behind an Ollama-compatible endpoint (`/api/chat`),
   - **Grok** via `POST https://api.x.ai/v1/responses`, default model
     `grok-4.20-non-reasoning` (the cheapest current text model), key from `XAI_API_KEY`,
   - or **mock** backends when neither is available.
3. Reports, per backend: accuracy against expected answers, errors, median and p90
   latency, tokens and **estimated** cost; per pair: agreement by task; every disagreement;
   and a per-task recommendation (offload or keep on the stronger model).

## Task types

| Task | Input | Answer compared |
|------|-------|-----------------|
| `classify` | email subject, sender, body, optional label set | `label` |
| `changed` | before/after page text, what matters | `changed` (true/false) |
| `extract` | document text, field names | every field, normalized (numbers, case) |

## Running it

```bash
offload                         # mock mode, bundled synthetic fixtures, no network
offload --task classify         # one task type
offload --live                  # real backends where available, mock for the rest
offload --live --backend local  # local model only (free)
offload --fixtures my.jsonl --json report.json
offload --price grok=1.25,2.50  # set rates (USD per 1M tokens) for the cost column
offload --check                 # free: fixtures, key set?, API reachable, model available
offload --live --backend grok --limit 3   # a first live run of three cases (a fraction of a cent)
```

Environment: `OFFLOAD_LOCAL_URL` (default `http://localhost:11434`),
`OFFLOAD_LOCAL_MODEL` (default `llama3.2`), `OFFLOAD_GROK_MODEL` (default
`grok-4.20-non-reasoning`), `XAI_API_KEY`.

**Live Grok calls cost money.** `offload` never calls a real backend unless you pass
`--live`. Get the owner's OK and an agreed budget first.

### Safety rails in live mode

| Rail | Default | Flag |
|------|---------|------|
| No key? Fall back to `mock-grok` with a note saying how to fix it | on | |
| Print a rough cost estimate before calling, and refuse if it is over budget | $0.50 | `--budget USD` |
| Stop calling once actual spend reaches the budget | $0.50 | `--budget USD` |
| Per-call timeout | 30 s | `--timeout S` |
| Retries with exponential backoff on network errors, 408/409/429 and 5xx | 2 | `--retries N` |
| Stop after a rejected key (401/403) or unknown model, instead of failing every case | on | |
| Key and account ids redacted from every error and report | on | |
| Only run the first N cases | all | `--limit N` |

Cost: for live Grok rows the report uses the cost the API itself reports for each call
(`usage.cost_in_usd_ticks`), so the cost column is real money, not an estimate. Other rows
use list rates, overridable with `--price`. Exit code is 2 if every call to a live backend
failed.

## Fixture format

```json
{"id": "cls-01", "task": "classify",
 "input": {"subject": "How much for a tune-up?", "from": "Jordan", "body": "..."},
 "expected": "sales"}
{"id": "chg-02", "task": "changed",
 "input": {"before": "City Lock - $34.00", "after": "City Lock - $29.00"}, "expected": true}
{"id": "ext-01", "task": "extract", "fields": ["invoice_number", "amount", "due_date"],
 "input": {"text": "..."}, "expected": {"invoice_number": "INV-7731", "amount": 1240.0,
 "due_date": "2026-04-15"}}
```

Build fixtures from **synthetic or scrubbed** examples. Never put real customer emails in
a fixture file.

## Reading the report

```text
MOCK MODE: no model was called; latency and tokens are simulated.

backend                 accuracy errors   p50 ms   p90 ms   tokens  est. cost
mock-local                 13/16      0      185      198     1778 $   0.0000
mock-grok                  16/16      0      481      489     1706 $   0.0023

recommendation (threshold 90%):
  classify: keep on the stronger model (mock-local 6/8 of expected answers)
```

In mock mode the "local" backend is a set of simple rules and the "grok" backend echoes
the expected answers, so the numbers only show what the report looks like. Run `--live`
against your own fixtures to get real numbers.

A real run of the bundled fixtures against Grok (December 2026) scored 14/16 for $0.0023;
the two misses are recorded in [BUILT-WITH-GROK.md](../BUILT-WITH-GROK.md). Both were
borderline fixtures, which is the point: the harness shows you where your labels and the
model disagree before you trust either.

## A sensible policy

- Offload a task when the local model matches expected answers at **90%+** on at least
  50 realistic fixtures, and its misses are the cheap kind (a false "changed" costs one
  extra big-model call; a false "not changed" misses a price drop).
- **Escalate on uncertainty:** have the local model answer first, and call the big model
  only for "yes", unparseable replies, or low-confidence labels.
- **Re-run monthly** and whenever you change the local model or the prompt.
