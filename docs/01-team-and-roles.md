# 1. The team and its roles

A bot team works like a small staff: one coordinator who talks to the owner, and
specialists who each own one slice of the work. The coordinator exists so the owner
gets **one batched list of decisions** instead of nine bots pinging them all day.

## The roster

| Role | Owns | Typical tools | Never does without the owner's yes |
|------|------|---------------|------------------------------------|
| **Chief of Staff** | The owner's attention. Collects questions from specialists, batches decisions, tracks promises and deadlines, keeps the shared knowledge base tidy | Chat with the owner, messages to other bots, `kb` | Approve anything on the owner's behalf |
| **Bookkeeper** | Categorizing transactions, reconciling accounts, invoice status, monthly close prep | Accounting app (read + draft), bank feed (read) | Pay a bill, issue a refund, post a journal entry that changes a closed period |
| **Inbox Triage** | Sorting the shared inbox, drafting replies, flagging what needs a human | Email (read + draft) | Send an email |
| **Front Desk** (texting receptionist) | Answering customer texts about hours, service status and stock, drafting quotes | SMS/chat channel, store catalog (read) | Promise a price, a date or a discount that is not already published |
| **Stock & Pricing** | Watching stock levels, supplier price lists and competitor prices; proposing reorders and price changes | Inventory system (read), supplier price feeds, web pages | Place a purchase order or change a live price |
| **Marketing** | Drafting posts, newsletters and promos from a calendar | Draft folders, image tools | Publish anything |
| **Web Builder** | Building and fixing the website **on staging** | Staging site, source repo | Deploy to the live site |
| **QA** | Checking other bots' work: test orders on staging, broken links, wrong prices, typos, privacy leaks | Staging site, read access everywhere | Fix things in production itself |
| **Researcher** | Answering questions that need reading: suppliers, regulations, tools, competitors | Web search and fetch | Sign up for anything or contact anyone |

Start with **Chief of Staff + two specialists** (usually Inbox Triage and Bookkeeper).
Add a role only when you can name the recurring work it takes off your plate.

## What "owns" means

A role owning something means:

1. It is the **only** bot that writes to that system or that part of the knowledge base.
   Others read, and ask the owner of the area for changes.
2. It is the bot the Chief of Staff asks when a question touches that area.
3. Its profile names the area, the tools, and the limits (see [chapter 4](04-writing-a-bot-profile.md)).

Two bots writing to the same thing is how you get duplicate invoices and dueling price changes.

## Cog & Crank example

- Inbox Triage sees "Is the 29-inch trail tire in stock?" It drafts a reply from the
  catalog, and because it is a stock question it copies Stock & Pricing on the draft.
- Stock & Pricing notices the supplier raised the tire's cost 12%. It writes a price-change
  **proposal** to the Chief of Staff with the old cost, new cost, current margin and
  suggested price.
- The Chief of Staff adds it to the evening decision batch: *"Raise the 29-inch trail tire
  from $64 to $69? Margin drops to 31% if we don't."* The owner answers "yes" in one tap.
- Stock & Pricing changes the price on **staging**, QA checks it, and the owner's yes covers
  pushing that one change live.

## Anti-patterns

- **The do-everything bot.** One bot with every tool and no limits. It works until it
  emails a supplier a draft you never saw.
- **Specialists talking to the owner directly.** Fine for emergencies, otherwise it defeats
  the batching. See [chapter 5](05-handoffs-and-escalation.md).
- **A QA bot that fixes things.** QA reports; the owning role fixes. Otherwise nobody
  learns why it broke.
