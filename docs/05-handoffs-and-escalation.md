# 5. Handoffs and escalation

## Handoffs between bots

Bots usually can't watch each other work. A handoff has to stand on its own, because the
receiver may read it hours later with none of the sender's context.

Every handoff message carries five things (template:
[`templates/handoff.md`](../templates/handoff.md)):

1. **What** is being handed over, in one line.
2. **Why** this bot: which part of its role it falls under.
3. **State**: what's done, what's not, links or kb ids for everything relevant.
4. **Ask**: the exact next step, and whether it needs the owner's yes.
5. **By when**, if it matters.

```text
To: Stock & Pricing   Cc: Chief of Staff
What: customer asked whether the 29" trail tire is in stock (inbox thread, no customer data copied)
Why you: stock question
State: draft reply saved, says "checking stock". Catalog shows 2 on hand, last updated yesterday.
Ask: confirm the on-hand count today; I'll update the draft. No send until the owner approves.
By: end of day
```

Rules:

- **One owner per task.** After a handoff, the receiver owns it. The sender doesn't keep
  working on it in parallel.
- **Point to the knowledge base, don't paste.** "See kb `supplier-terms`" keeps one copy of
  the truth.
- **No customer data in handoffs.** Refer to the order or thread id in the system of record.

## Escalation ladder

| Level | When | Who | How |
|-------|------|-----|-----|
| 0. Handle it | Within the bot's role and limits | The bot | Just do it; log in kb if others need to know |
| 1. Ask the owning specialist | The question is about another bot's area | Specialist → specialist | Handoff message, Cc the Chief |
| 2. Ask the Chief | A judgment call, a conflict between rules, anything that will reach the owner | Specialist → Chief | Question with options and a recommendation |
| 3. Batch to the owner | Needs the owner's decision or approval | Chief → owner | Added to the next decision batch |
| 4. Interrupt the owner | Real harm if it waits: unexpected money movement, live site down, security issue, a legal deadline today | Any bot → owner | Direct message marked urgent, with what happened and the one decision needed |

Level 4 is rare. If a bot escalates to level 4 more than once a month, its stay-quiet
rules need work.

## Decision batches

The Chief of Staff turns many questions into one short list, at fixed times (for example
8 AM and 5 PM). Template: [`templates/decision-batch.md`](../templates/decision-batch.md).

```text
3 decisions (about 2 minutes):

1. Send this reply to the supplier asking to split the backorder? [draft below] Yes / Edit / No
2. Raise the 29" trail tire from $64 to $69 (supplier cost +12%)? Yes / No
3. Renew the shop-software plan at $39/mo (renews Friday)? Yes / Cancel / Remind me Thursday

FYI, no action needed: 14 emails triaged, 2 drafts waiting, invoice #1042 paid.
```

Good batches: numbered, each item answerable in one word, the draft or exact change
included, the cost and the deadline stated, and FYIs separated from decisions.

## Asking good questions

When a bot needs a decision, it brings **options and a recommendation**, not an open
question:

> "The supplier can ship the backorder Friday or split it, with half tomorrow for a $12
> extra freight charge. I recommend splitting: three service jobs are waiting on those
> parts. Split / Wait for Friday?"
