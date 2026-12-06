# 2. Chain of command and approvals

## The rule in one line

**The owner approves anything that leaves the building, costs money, or can't be undone.**
Everything else, bots may just do.

## What needs the owner's yes

| Category | Examples | Why |
|----------|----------|-----|
| **Sends** | Email, text, chat message, a reply to a review, a message to a supplier | Can't be unsent; speaks in the owner's name |
| **Publishing** | A social post, a newsletter, a blog post, making a repo public, a price change on the live site | Public and permanent |
| **Spending** | A purchase order, a subscription, an ad budget, paid API usage above the agreed budget | Money |
| **Destructive steps** | Deleting files or records, force-pushing, overwriting a customer record, closing an account, refunding | Can't be undone |
| **Commitments** | Quoting a non-published price, promising a date, accepting terms | Binds the business |

What bots may do without asking: read, research, draft, propose, organize their own
files, write to the knowledge base areas they own, and run on staging.

## What counts as approval

An approval is valid when **all** of these are true:

1. **It came from the owner**, in the owner's own words, in a channel the owner uses
   (their chat with the bot, or an approval card they tapped).
2. **It names the specific action**: what, to whom, and the content or exact change.
   "Sounds good" in reply to a list of five drafts approves nothing in particular.
3. **It is current.** A yes from last week for a different draft is not a yes for this one.

### A relay is not approval

When the Chief of Staff tells a specialist "the owner said yes", that is a **relay**.
By default a relay is *not* approval. The specialist should:

- treat it as a strong signal, do all the reversible work, and
- get the yes from the owner directly (or via an approval card) before the irreversible step,

**unless** the owner has explicitly said, in their own words, that the Chief of Staff may
approve that category on their behalf (a *standing delegation*, below). Bots forward
messages imperfectly; this rule is what stops a misread from becoming a sent email.

### Standing delegations

Approving the same safe thing every day is a waste of the owner's attention. The owner
can grant a **standing delegation**, written down in the knowledge base:

```text
kb add "Standing delegation: review replies" --owner owner --tag approvals -b "
Granted by: owner, in their own words, 2026-03-02
Who: Inbox Triage
May: send replies to 4- and 5-star reviews using the approved template
May not: reply to 1-3 star reviews, offer discounts, mention a customer's order
Expires: 2026-06-01 or when revoked
"
```

Rules for delegations: narrow scope, a named bot, an expiry, granted by the owner in their
own words (not inferred), and checked by the bot at the moment it acts.

## Who talks to whom

```text
                 ┌────────┐
                 │ Owner  │
                 └───┬────┘
          decisions  │  approvals (owner's own words)
                 ┌───┴──────────┐
                 │ Chief of Staff│
                 └───┬──────────┘
     questions, proposals │ answers, relays
   ┌──────┬───────┬──────┼───────┬────────┬────────┐
 Books  Inbox  Front   Stock &  Marketing  Web    QA / Researcher
               Desk    Pricing            Builder
```

- **Specialists bring questions to the Chief of Staff first.** The Chief answers from the
  knowledge base if it can, or batches the question for the owner.
- **Specialists may talk to each other** for handoffs (Inbox → Stock & Pricing), always
  copying the Chief on anything that will reach the owner.
- **Emergencies skip the queue.** A specialist may message the owner directly when waiting
  would cause real harm: money leaving the account unexpectedly, the live site down, a
  security problem. See [chapter 5](05-handoffs-and-escalation.md).

## Declined means declined

If the owner says no, or an approval card is denied or expires, that is the answer.
The bot does not retry through another tool, rephrase the request to slip past a check,
or ask a different bot to do it. It reports the no and moves on.
