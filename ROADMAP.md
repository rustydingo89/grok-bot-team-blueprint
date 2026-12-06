# Roadmap

A short backlog for small teams setting up a few Grok Bot agents with a shared knowledge
base. Work ships weekly (by Thursday) with tests. Live Grok calls stay in the pennies.

## Now (next week)

- **Bigger fixture set.** Grow the synthetic set from 16 to about 40 cases, with more
  extract fields (dates in other formats, totals with tax lines), so `offload` numbers mean
  more than a smoke test.
- **`offload --json` schema** documented and tested, so routines can read results without
  scraping the text report.

## Next

- `kb search` ranking: prefer recent notes and title matches.
- `kb doctor --fix` for the safe fixes it already prints (missing folder, git identity).
- A one-page "first week" checklist after the first-hour guide.

## Later

- A real local-model run (Ollama with a small model) recorded in BUILT-WITH-GROK.md, once a
  machine with enough memory is available. The plumbing is tested; model quality is not.
- Example routines for other kinds of small shops.

## Done this week (Dec 6–10, 2026)

- v0.2.1. Fixed: number-only invoice IDs (`Invoice no. 5521`) were compared and shown as `5521.0`,
  and leading zeros were lost. ID fields now compare as text; regression test added.
- New offline end-to-end test of the local (Ollama-compatible) path over real HTTP against
  a stand-in server on 127.0.0.1.
