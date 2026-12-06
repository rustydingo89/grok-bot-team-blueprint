# 9. Getting started: a one-week rollout

**Day 1: foundations.**
Create a private repo for the knowledge base. `kb init`, then add five notes: hours,
return policy, service pricing, top suppliers (roles and terms, no personal contacts),
and "how approvals work" (copy [chapter 2](02-chain-of-command.md)). Put secrets in your
bot runtime's env or vault; add `.env` to `.gitignore`.

**Day 2: the Chief of Staff.**
Fill in [`templates/profiles/chief-of-staff.md`](../templates/profiles/chief-of-staff.md).
Turn on the [daily digest](../routines/daily-digest.md). For now the digest just covers
your calendar and the kb.

**Day 3: the first specialist.**
Usually Inbox Triage: drafts only, no sends. Turn on [inbox triage](../routines/inbox-triage.md).
Review every draft for a few days and edit its profile's voice section as you go.

**Day 4: the second specialist.**
Usually the Bookkeeper, read and draft only. Turn on
[invoice follow-up](../routines/invoice-follow-up.md).

**Day 5: tune the noise.**
Everything that pinged you and didn't need to: add it to that bot's "stay quiet when"
section. Everything you approved three times in a row: consider a narrow, expiring
standing delegation.

**Day 6: measure cheap checks.**
Write 30-50 synthetic fixtures for your most frequent checks and run `offload`. With a
local model installed, run `offload --live --backend local` (free).

**Day 7: weekly review.**
Turn on the [weekly review](../routines/weekly-review.md). Decide whether you need a
third specialist. Name the recurring work it would take off your plate before adding it.
