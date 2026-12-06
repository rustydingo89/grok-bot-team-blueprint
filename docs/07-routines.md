# 7. Routines

A routine is a prompt that runs on a schedule or a trigger. Most of a bot team's value is
in routines: the work happens without anyone asking.

Ready-to-use prompts are in [`../routines`](../routines):

| Routine | Owner | Schedule | Speaks up when |
|---------|-------|----------|----------------|
| [Daily digest](../routines/daily-digest.md) | Chief of Staff | Weekdays 7:30 AM | There is at least one decision, deadline or anomaly |
| [Inbox triage](../routines/inbox-triage.md) | Inbox Triage | Every 30 min, business hours | Something needs a human today |
| [Stock or price watch](../routines/stock-price-watch.md) | Stock & Pricing | Daily 6 AM | A reorder point is crossed or a tracked price moves past the threshold |
| [Invoice follow-up](../routines/invoice-follow-up.md) | Bookkeeper | Mon and Thu 9 AM | An invoice is overdue past the reminder schedule |
| [Weekly review](../routines/weekly-review.md) | Chief of Staff | Friday 4 PM | Always (it is the one routine that always reports) |

## Anatomy of a routine prompt

Each template has the same parts:

- **Trigger:** schedule or event.
- **Inputs:** where to look, including `kb` searches to run first.
- **Steps:** numbered, specific.
- **Output:** the exact format of the report, or the drafts it leaves.
- **Stay quiet when:** the conditions under which it reports nothing at all.
- **Never:** the actions this routine must not take, even if it seems helpful.

## Silence is a feature

A routine that reports "nothing to report" every 30 minutes trains the owner to ignore
it. Rules of thumb:

- **Default to silence.** Report only changes, decisions and deadlines.
- **Remember what you already said.** Keep seen-state (a kb JSON note or a state file) so
  the same overdue invoice doesn't get reported every run.
- **Batch, don't stream.** Specialists' routines send findings to the Chief of Staff, who
  folds them into the digest; only level-4 emergencies go straight to the owner.
- **Count instead of list** for FYIs: "14 emails triaged, 0 need you."

## Cheap checks first

Many routine steps are yes/no checks: *has this page changed?*, *is this email spam?*,
*did the invoice total parse?* Those can run on a small local model first, with the
big model called only when the answer is "yes" or uncertain. See
[chapter 8](08-local-model-offload.md).
