# Start here: your first hour

By the end of this hour you will have the tools installed, a working team knowledge base in
git, a first look at the offload report, and a Chief of Staff profile and daily digest
routine ready to paste into Grok Bot. Every step has a checkpoint: what you should see. If
you see something else, the [troubleshooting guide](troubleshooting.md) has the fix.

Times are what a newcomer needs, reading included. Commands are for macOS or Linux; on
Windows use WSL, or replace `source .venv/bin/activate` with `.venv\Scripts\activate`.

## 0. Check the prerequisites (2 min)

```bash
python3 --version     # 3.9 or newer
git --version         # any recent git
```

**Checkpoint:** both print a version. Nothing else is required: `kb` and `offload` use only
the Python standard library, and nothing in this hour costs money.

## 1. Clone and install (5 min)

```bash
git clone https://github.com/rustydingo89/grok-bot-team-blueprint.git
cd grok-bot-team-blueprint
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
kb --version && offload --version
```

**Checkpoint:**

```text
kb 0.2.1
offload 0.2.1
```

The virtual environment matters: many systems refuse a plain `pip install` without one
("externally-managed-environment"). Open a new terminal later? Run
`source .venv/bin/activate` again from this folder.

## 2. Create the team knowledge base (10 min)

Pick a folder that is not inside this repo. It holds your business's shared memory, so it should
become a **private** git repo.

```bash
export KB_DIR=~/team-kb KB_AGENT=chief
kb init --git
```

**Checkpoint:**

```text
created /home/you/team-kb
git repo created and first commit made. Add a PRIVATE remote with `git -C <dir> remote add origin <url>`, then `kb sync` pushes to it
```

If it says "Before `kb sync` can commit, tell git who is committing", run the two
`git config` lines it prints. That is normal on a fresh machine.

Now add and change a note, the way a bot would:

```bash
kb add "Return policy" -t policy --owner chief -b "30 days with receipt."
kb add "Shop hours" -t policy --owner chief -b "Tue-Sat 10-6. Closed Sun-Mon."
kb search return
kb edit return-policy -a "Store credit only after 30 days."
kb history return-policy
```

**Checkpoint** (dates will be today's):

```text
added return-policy
added shop-hours
return-policy                    md   2026-12-06 chief          policy                   Return policy
updated return-policy
v1  2026-12-06T18:47:08Z  add   by chief
v2  2026-12-06T18:47:08Z  edit  by chief
```

Try to store a secret. `kb` should refuse it:

```bash
kb add "Supplier login" -b "password: hunter2hunter2"
```

```text
kb: refused: note looks like it contains a secret (password assignment). Keep secrets in env vars or a vault, never in shared memory.
```

Finally, ask `kb` whether the setup is healthy, and commit:

```bash
kb doctor
kb sync
```

**Checkpoint:** `kb doctor` ends with `all good` (a `WARN` about no remote is fine for
now), and `kb sync` prints `committed local changes` then
`no remote configured; committed locally only`.

To make it truly reset-safe, create an empty **private** repo on your git host and run
`git -C ~/team-kb remote add origin <its URL>` then `kb sync`. A new machine gets the whole
memory back with `git clone`.

## 3. Read the rules (10 min)

Read these three short chapters. They are the part that keeps you in control:

1. [The team and its roles](01-team-and-roles.md)
2. [Chain of command and approvals](02-chain-of-command.md): what needs your yes, and
   why "the owner said yes" from another bot is not a yes
3. [Safety rules](03-safety-rules.md)

**Checkpoint:** you can answer "which of my bots may send an email without asking me?"
(Answer for now: none.)

## 4. Write your Chief of Staff profile (15 min)

```bash
cp templates/profiles/chief-of-staff.md ~/my-chief-of-staff.md
```

Open the copy and replace Cog & Crank Cycles (the made-up bike shop in every example) with
your business: what the Chief of Staff owns, what it must bring to you, when it stays
quiet. [Chapter 4](04-writing-a-bot-profile.md) explains each section. Then file it in the
team memory:

```bash
kb add "Chief of Staff profile" -f ~/my-chief-of-staff.md -t profile --owner owner
kb list --tag profile
```

**Checkpoint:**

```text
added chief-of-staff-profile
chief-of-staff-profile           md   2026-12-06 owner          profile                  Chief of Staff profile
```

Paste the same profile into your Chief of Staff bot's instructions in Grok Bot.

## 5. Turn on the first routine (8 min)

Open [`routines/daily-digest.md`](../routines/daily-digest.md), fill in the `<angle
bracket>` parts, and paste it into a scheduled routine for your Chief of Staff bot. Read its "stay
quiet when" section: a routine that reports nothing on a quiet day is working.

**Checkpoint:** the routine is saved with a time, and you know what tomorrow's digest
will and won't include.

## 6. See which checks a cheap model could take (10 min)

```bash
offload
```

**Checkpoint:** the report starts with `MOCK MODE: no model was called` and shows
`mock-local 13/16` and `mock-grok 16/16`. Mock mode needs no network, keys or money; it
shows you how to read the report (see [chapter 8](08-local-model-offload.md)).

Then check whether live mode would work, for free:

```bash
offload --check
```

Without a key you will see `WARN  XAI_API_KEY is not set` and `all good`. That's fine.

**Optional, costs a fraction of a cent, owner's OK first:** with `XAI_API_KEY` in your
environment (from your vault, never typed into a file in this repo):

```bash
offload --live --backend grok --limit 3
```

It prints a cost estimate before calling and stops at `--budget` (default $0.50). The
report's cost column for Grok is what the API says it charged.

## You're done

In about an hour you have: tools installed, a git-backed team memory with a doctor, the
approval rules read, a Chief of Staff profile in memory and in Grok Bot, a daily digest
scheduled, and a way to measure which checks can go to a cheaper model.

Next: the [one-week rollout](09-getting-started.md) adds a specialist a day.
