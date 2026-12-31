---
name: next
description: Recommend what to work on next in the current repo, ranked by cost of delay against size. TRIGGER at the start of a session, or when the user asks what to work on next and you are not already partway through something. When the user names a goal, an epic or a backlog to rank, use `prioritize` instead.
---

Recommend one to three things to work on next, say why, and stop. The user decides. Recommending
an item is not a decision, so reading a repo requires only before a decision, such as loading its
decision records, is skipped, and the report says so.

## Cost of delay against size decides

Every item is ranked by the rule in `~/.agents/standards/prioritization.md`, the same rule
`prioritize` applies: cost of delay judged against size, with harm that is happening now ranked by
what its delay costs rather than by its kind. Read it before ranking. This skill differs from
`prioritize` only in focus: it looks at the current repo, recommends one to three items, and uses
kind as a first guess at the order.

Each kind of work has a cost of delay that often behaves predictably, which is why kind gives the
first guess below:

- **Work in flight** costs developers every day it waits: context is lost, branches go stale, and
  conflicts accumulate, while nothing it was meant to deliver reaches anyone.
- **Bugs** cause pain or harm each time someone meets them.
- **Started features** leave users without something already partly built, and the partial work
  decays like work in flight.
- **Maintenance** problems slow or mislead every later session, so fixing them before new work
  starts spares that work the cost.
- **New features** cost users the workaround they use each day without them.
- **Questions** cost nothing on their own. They carry the cost of delay of the work they block.

Kind is only a first guess, and cost of delay against size is the rule. Each recommended item's
rank rests on its own cost of delay against size, and where that moves it away from its kind's
place, the report gives the sentence that moved it.

## The repo's docs come first

Read the repo's `CLAUDE.md` or `AGENTS.md`, and the docs they point to about what to work on, how
work is tracked, and what makes a delay costly in this project. Where they state an order, a
convention or a cost, follow it wherever the standard leaves the question open, and name the doc in
the report. They never override the standard's Musts. Everything below is the default for what they
leave unsaid.

## Where work lives

Find each source; none is assumed.

- **In flight:** uncommitted changes (`git status`), commits on the default branch not yet pushed,
  branches other than the default, and open PRs. A branch whose PR was closed unmerged is not in
  flight; report it for deletion.
- **Trackers:** the ones the repo's docs name, such as GitHub Issues, Jira or Linear. Invoke the
  matching `use-*` skill, where one exists, before the first call. Pass a `--limit` above the
  largest count you expect to every list, because the default stops at 30 without saying so. For
  Jira, read the backlog with the script `use-jira` names; it takes no `--limit`.
- **Open questions:** a folder such as `docs/questions/`, one file per question.
- **TODO and FIXME comments**, only when the repo has no tracker.

When the sources are unclear, such as two trackers that both look current, rank from the one that
looks current, name both in the report, and ask which to use.

Kind comes from labels, or from an issue type where the tracker sets one. `bug` and `maintenance`
decide the kind wherever they appear. A `feature:<name>` label marks an issue as a feature as fully
as `feature` does when the issue carries neither of them, and on an issue of any kind it names the
feature the issue belongs to. Where a repo's labels or types are not `bug`, `feature` and
`maintenance`, map them to those kinds and state the mapping in the report.

An issue labelled `status:agent-working` already has an agent on it and is not ranked, unless the
PR for it is closed, in which case report the label as stale. The `status:*` labels belong to the
routines in `tools/claude/config/routines/` that implement issues, and say nothing else about
priority.

## Default order

Harm happening now ranks first where what its delay costs is greater than what the other work would
deliver, as the standard's Must on harm describes. The first guess for the rest is this order:

1. **Work in flight:** uncommitted changes, unpushed commits, a branch other than the default, or
   an open PR. It leads work of comparable cost of delay, as the standard's Should on work in
   flight says, not all work.
2. **Bugs**, by how often each one hits and how bad it is when it does, wherever they sit.
3. **Started features:** a milestone, epic or parent issue with some of its issues closed. Read its
   plan of record, which usually lives in the parent's comments rather than its body, then judge
   which item comes next from that plan, its `blockedBy` links and the current state of the code,
   ranking its remaining steps as the standard ranks a path toward a goal: by when each can start
   on the path to the feature's first milestone.
   That item need not be an issue yet: where the repo's docs plan work that has no issue, such as
   a milestone slice, the planned step ranks here too. Between started features, cost of delay
   against size decides.
4. **Maintenance.**
5. **New features**, and milestones or epics not yet started.
6. **Questions no issue cites.** Attach each one to the issue it blocks, which moves it up the
   order, or propose deleting it as obsolete. Answering a question that nothing needs yet decides
   it before the information that would improve the answer exists.

A started milestone or epic lifts only its feature work. Its bugs and maintenance rank by their own
kind, so a milestone of maintenance work does not make its issues rank as a started feature.

**Issues with no kind** rank by a kind you propose from the title, reading the body only when the
title leaves it unclear, and the report marks that kind as proposed. Where the tracker records kind
as an issue type rather than a label, propose the type.

**Feature labels.** Where the repo defines `feature:*` labels, as its label list shows, each feature
issue without one gets a proposal: a `feature:<name>` label that fits, replacing a `feature` label
the issue already has, or `feature` when none fits. The report names each issue that fits none
rather than inventing a label.

At the end of the report, list each proposed kind and label, or propose closing the issue as
obsolete or as a duplicate, saying what you checked. Apply nothing until the user approves the
batch.

Who filed an issue does not affect its rank. Within a rank, weigh how often the problem affects
someone and how bad it is when it does, against its size.

## Before recommending

Check these only for the candidates you are about to recommend, and for any item that moves into
their place, never across the whole tracker. The standard says what each finding does to the rank;
this says where to look.

- **A decision comes first.** An unmade decision appears as a question file the issue or planned
  step cites, or as an open decision recorded in the issue or its comments. Read the cited file and
  the comments to judge whether the dependency is real, since a citation alone can be background.
- **The problem still exists.** Confirm it against the code.
- **Nobody has started it.** Read the issue's state, comments and relationships rather than its
  body, which is a brief and cannot show whether anyone began.

## Report

For each recommendation, three or four lines: the item, its rank, its size with what it was judged
from (never a time), and the sentence of evidence that decided it, including any sentence that moved
it across a kind boundary. Name any item whose metadata disagrees with its consequences, such as a
`priority: low` on a live breach. Name the repo docs you followed and anything you skipped. Name
anything ambiguous, such as two started features whose next items tie, rather than picking.

End by offering `scan-ideas` for a ranking of the whole backlog. If nothing is left anywhere, say so
and offer `scan-gaps`.

When the user chooses a step, offer to open a fresh session on it, named for its ticket, and open it
only on their yes. Offer one for each step they choose that can start now. The ranking session
never starts the work itself, and before offering, it says when another session is already on that
ticket.
