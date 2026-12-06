# Changelog

## 0.1.0 (unreleased)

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
