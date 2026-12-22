---
name: write-decision-record
description: Template, voice rules and a check for writing or revising a decision record (an ADR) in any repo's `docs/decisions/`, `docs/adrs/` or equivalent folder. Use it for every new record and every edit to an existing one, after `uphold-standards` has loaded `decision-making.md`. The record states one decision, what it closes and what reopening it would cost, worded so it stays true while the code that carries it out is renamed, moved or resized.
allowed-tools: [Bash, Read, Write, Glob, Grep]
---

# Writing Decision Records

A decision record says what was decided, why, and what that makes harder later. It is read years
after the code it governs has been renamed, split and moved, so it says nothing that can change
while the decision still holds. The reasoning that produced the decision follows
`decision-making.md`; this skill is the form the record takes.

## Workflow

1. **Name the decision in one sentence.** It is the title, a claim in the present tense: "The
   billing job keeps its state in a SQLite file on the host". If the sentence needs "and" to
   join two choices, test each with the bundle test below before going on.
2. **Apply the bundle test to every sentence you mean to put under Decision.** Could a reasonable
   person decide the title one way and this sentence the other way? If so, it is a second
   decision. Triage it with the three tests at the top of `decision-making.md`: one that holds any
   test gets its own record, and one that holds none is recorded in the commit message, with why
   each test fails.
3. **Write What this closes and Rejected before Why.** Writing the costs first keeps Why from
   becoming a case for a choice already made.
4. Draft a new record from the template, and an edit in the shape the record already has, unless
   the edit is there to move the record into the template. Draft in a file in a folder from
   `mktemp -d` when the wording needs approval before it lands, or in place when the approved design
   already shows it.
5. **Examine the draft** as **Examining a record** below says. Fix each problem the check prints and
   each question answered no, then examine it again, until the check exits 0, where its case runs
   it, and no question is answered no.
6. Read what you wrote once more against the voice rules, which cover more than the examination
   does.

## Template

```markdown
# <The decision, as a present-tense claim>

**Status:** accepted, <YYYY-MM-DD>

**Context.** <What the system has to do that forced a choice, and the facts that bound it.>

**Decision.** <The one choice, in the system's terms.>

**Why.** <What the choice gives the system, each claim sourced: measured, sourced or reasoned.>

**What this closes.** <What the decision makes impossible or harder, and the concrete work
reopening each would take. Say which direction is cheap to reverse and which is not.>

**Rejected.**

- **<An option a competent person would have chosen.>** <The one reason that disqualifies it.>
  This would change if <the condition that would reverse the rejection>.

**Revisit when** <an observable condition, never a date>.
```

The check requires these sections, in this order, and no others. A note that fits none of them,
such as a list of costs, belongs in What this closes.

## Examining a record

A record is in the template when it has a line starting `**What this closes`. How it is examined
depends on the change made to it:

| The change                                   | Check   | Questions | Asked of         |
| -------------------------------------------- | ------- | --------- | ---------------- |
| A new record                                 | run     | 1, 2, 3   | the whole record |
| An edit, in the template before or after it  | run     | 1, 2, 3   | the whole record |
| Any other edit that changes what is decided  | not run | 1, 2, 3   | the changed text |
| Any other edit                               | not run | 1, 2      | the changed text |

An addendum that extends or narrows the decision changes what is decided. A status line marking the
record superseded or retired does not, because the new record holds the decision or there is nothing
left to decide.

**The check** is
`uv run <this skill's folder>/scripts/check_decision_record.py <record.md> --repo <repo>`. Exit 0 is
a pass. Exit 1 lists the problems. Exit 2 means it could not run, which is never a pass. `--repo` is
the repo whose code the record governs; it may be left out when the record is already in it. The
last two cases skip the check because it fails on parts the edit never touched.

**The questions** are ones the check can't answer. Each no is a problem, quoted with its sentence:

1. Would each sentence still be true after the code that carries the decision out was renamed,
   resized or moved?
2. Is each choice it makes part of the decision in the title, so that nobody could decide the title
   one way and that choice the other way?
3. Does it say what the decision closes, and what concrete work reopening each closed option would
   take?

**The result** gives the check's outcome beside the problems: passed, failed, or "not checked" with
the reason, such as a record outside the template or exit 2. Without that line, a skipped check
reads as a pass.

## Voice rules

**Nothing that can change while the decision holds.** Leave out the files, functions, classes,
tables, views, commands and folders that carry the decision out, the current size or configuration
of what it governs, and the state of the work. Say what each one does for the decision instead:
"the one module that opens the database", not its path; "the log of changes", not its table name.
The decision itself may name a technology it chose, such as SQLite, because changing that would
reopen it.

**One decision.** Decision holds one choice. Sentences that pass the bundle test as second
decisions go to their own record or to the commit message, as step 2 says.

**What this closes names concrete work.** Each closed option says what reopening it would take,
such as "a one-off copy of a few small tables, plus rewriting the code that reads and writes
them", and which direction is cheap. "This limits flexibility" says nothing a reader can weigh.

**Each rejection has one reason.** The one that disqualifies the option on its own, then what
would reverse it. A rejected option is one a competent person would have chosen; a record with
none recorded no decision. For a decision that follows necessarily from another, the rejection
says that reversing it means reversing that one.

**Revisit when is observable.** A condition someone can see happen, such as a measured slowdown or
a second writer appearing.

**Facts carry their provenance.** A figure says how it was measured and when. A claim nobody
checked says so.

**Plain prose.** Each paragraph on one line where the repo's existing records do so, otherwise the
repo's wrap width. No em dashes, metaphors or closing flourishes.

## Example (illustrative)

Before. The check refuses it for a path and a table name, and the bundle test finds other
decisions bundled into it: the access library, the change log and the migration scheme.

> **Decision.** Invoices live in one SQLite file on the host, opened only by `billing/db.py`
> through Python's built-in `sqlite3` module, with no ORM. Each change is a row in
> `invoice_events`, and the schema is a numbered list of SQL migrations.

After:

> **Decision.** Invoices live in one SQLite database file on the host's own disk, written only by
> the billing job.
>
> **What this closes.** Only one process can write at a time, so nothing on another machine can
> write invoices. Reopening that means moving the data to a database server, which is a one-off
> copy of a few small tables, plus rewriting the code that reads and writes them.

The change log got a record of its own. The access library and the migration scheme went to the
commit message, because each is cheap to change while one module holds all the code that touches
the database.
