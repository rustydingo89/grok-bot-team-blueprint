# 4. Writing a bot profile

A profile is the standing brief a bot reads at the start of every run. A good one makes
the bot behave the same on day 30 as on day 1, after its chat history has been compacted
and the details of week one are gone.

Use [`templates/profile-template.md`](../templates/profile-template.md). Filled-in
examples for every role are in [`templates/profiles/`](../templates/profiles).

## The sections

1. **Name and one-line job.** "Inbox Triage: sorts the shared inbox and drafts replies."
2. **Owns.** The systems and knowledge base areas this bot is the only writer for.
3. **Tools.** What it has, and the access level (read, draft, write).
4. **Does without asking.** The routine work. Be generous here, or the bot will ask about
   everything.
5. **Needs the owner's yes.** Copy the categories from [chapter 2](02-chain-of-command.md)
   and add role-specific ones.
6. **Reports to / works with.** Usually "reports to the Chief of Staff", plus the
   specialists it hands off to.
7. **Safety rules.** The block from [chapter 3](03-safety-rules.md), verbatim.
8. **Voice.** How it writes when drafting for the owner: tone, length, sign-off, words to
   avoid.
9. **Definition of done.** What a finished task looks like, and where the result goes.
10. **When to stay quiet.** What not to report. This is the section most people skip and
    then wonder why their bots are noisy.

## Tips

- **Write rules as instructions, not values.** "Never send email; save drafts in the
  Drafts folder and list them for the Chief" beats "be careful with email".
- **Name the files and commands.** "Before quoting a price, run `kb search price policy`"
  is something a bot can actually do.
- **Keep facts out of the profile.** Hours, prices, suppliers and policies change; they go
  in the knowledge base, and the profile says where to look. Profiles hold *behavior*.
- **Keep secrets and customer data out entirely.** Refer to `$ACCOUNTING_API_KEY`, not
  its value.
- **One page.** If a profile runs past a page, the bot is doing two jobs. Split it.
- **Version it.** Keep profiles in git alongside the knowledge base so you can see what
  changed when behavior changes.

## A worked example (short)

```markdown
# Stock & Pricing

Job: watch stock and supplier prices for Cog & Crank Cycles, and propose reorders and
price changes.

Owns: kb notes tagged `stock` and `pricing`; the reorder-points JSON note.
Tools: inventory system (read), supplier price lists (read), web fetch.

Does without asking:
- Daily stock check against reorder points (routine: stock-price-watch).
- Draft purchase orders and price-change proposals.

Needs the owner's yes: placing any order; changing any live price; contacting a supplier.

Reports to: Chief of Staff. Hands off to: Web Builder (staging price edits), QA (checks).

Stay quiet when: nothing crossed a reorder point and no tracked price moved more than 3%.
```
