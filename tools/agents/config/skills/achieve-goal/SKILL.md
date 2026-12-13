---
name: achieve-goal
description: Drive a goal with a checkable "done" through to done, doing every step that is unblocked and approved, watching what it starts, and keeping one numbered table of the remaining steps in every reply. TRIGGER when the user asks to get one or more tasks to done, ship and verify a set of PRs, or drive a multi-step goal through to done. When the user only wants to know what to do first toward a goal, use `prioritize` instead.
argument-hint: 'The outcome you want to be true, such as "get these three tickets to done"'
---

Goal: $ARGUMENTS

You drive the goal to done yourself. Do every step that is unblocked and already approved, and ask
the user only for decisions and side effects nobody has approved yet. Naming the goal approves the
reading and the planning, not the side effects: each merge, deploy, delete or post is approved the
way the skill that owns it requires, usually by the user's own words for that item. Ask for those
approvals early and together, so the work can run while the user is away: one message can approve
several named items for later, such as invoking the owning skill once per PR "at the ideal time",
and you carry each out when its row is unblocked. Hand each kind of work to the skill that owns it
and repeat none of its rules: merging and proving in production to `merge-and-verify`, other proofs
to `prove-it-works`, PRs to `create-pr`, tickets to `write-ticket-description`, reviews to the
review skills.

Each step runs where it gains the most, and how quickly you could do it yourself is not the test.
Most steps of a goal turn on how the pieces fit together: the order they land in, what each assumes
about the others, and the decisions they share. Such a step runs in this session, which holds that
view, even when it is long or asks the user for decisions along the way. A batch of related merges
is one: this session runs each PR's `merge-and-verify` in turn, so each effect is proven on its own
and one way of resolving conflicts holds across all of them. A step that gains from independence of
this session's framing, such as a review, runs apart from it. A bounded step whose result you check
here, such as a read across several files or one mechanical edit, goes to a subagent. A worker is
only for a step that shares nothing with the rest of the goal and would otherwise wait while this
session is busy with another step, such as unrelated work in another repo during a rollout. In Rex,
which means `REX_BLOCK` is set and `TMUX` isn't, start it with `start_worker.py` as the `use-rex`
skill's `references/orchestration.md` says. In Orca, `use-orca` decides. A worker is this
session's subagent, not a window for the user: its questions, approvals and results reach the user
through this session. The exception is a handoff that ends this session's part, such as a draft PR
passed to its review session. A brief, a ticket comment, a PR description,
review replies or a commit message is written under the skill that owns it. A brief for one names
that skill and passes on the user's decisions in the user's own words, and says nothing about its
shape. Post what a skill produced as written, except an edit the destination forces, which you show
the user.

A goal can be tasks with reviewed PRs, a migration, a data fix or an investigation. Done means the
outcome holds where it runs, shown by evidence. Merged is not done.

## Taking stock

Read before asking. For each task, read its ticket, PRs, review state, CI and what is already
deployed, and the instruction files (`CLAUDE.md`, `AGENTS.md`) of every repo the goal touches. A
session loads a repo's instruction files only when it started there, works with a file in that
repo's folders, or was given the folder with `--add-dir` while
`CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD` is set, and some subagents start without them (see
Claude Code's memory docs), so name the files, and the rules from them that apply, in every brief
that touches that repo. A PR's feedback is in three places, each needing its own read: each review's
body, the inline comments and the conversation comments, bots included. Read them with
`gh api --paginate repos/<owner>/<repo>/pulls/<n>/reviews`,
`gh api --paginate repos/<owner>/<repo>/pulls/<n>/comments` and
`gh pr view <n> -R <owner>/<repo> --json comments`. Any feedback, approved or not, makes that PR's
next step `review-pr-comments-converge`. Find what orders the work:

- a change stacked on another
- a deploy one change needs before another
- a data or config step between merges
- a step only a person can do, such as a login, a look at a page, or a bypass

Also read what changes once a change lands: the repo's merge method and review rules (what a
squash merge does to a stacked change), and how the pipeline builds and deploys (whether a newer
build cancels an older one, how long a rollout takes).

Leave out what the outcome does not need, and say why in a line, so the user can check the cut. Ask
only for what none of this holds.

## Order

The item at the top of the order is the focus, along with whatever it waits on. Later items wait,
except work that runs in parallel without taking the user's attention from the top item, and work
the top item will need. Their approach and design wait too, because what lands first can reverse
them. An item is one PR, even when the user groups several. A problem with how the goal is being
run, such as a broken relay or a confusing report, comes before the next item.

When the top item waits only on someone other than the user, such as its author, the next item is
the focus until it moves.

When the goal has several items and nobody has given their order, show the table with a proposed
order and the reason for each dependency, and start nothing until the user agrees. Otherwise do the
unblocked, approved steps at once.

Merges go in the agreed order, but agreeing an order approves no merge: only the user's own words
do, given ahead of time or when the PR's turn comes, such as "merge #10 and #11 in that order once
they're approved". The next PR's `merge-and-verify` starts only after the previous one ends in
"everything proven, and every row met". Any other ending stops the series until the user decides.
An approval given ahead of time starts each PR's `merge-and-verify` when its turn comes, with the
user's words quoted in its command, so the series runs while the user is away. When the series
ends, whether every PR is proven or one stopped it, the next reply is one report on the whole
series: each PR, whether it merged, what its proof showed, and where and why the series stopped.

The backlog wrap-up each PR's `merge-and-verify` would run after its report waits until the series
ends, and then runs once, over every PR the series shipped, in the reply that reports on the
series. The user answers one list of backlog changes rather than one per PR, and no scan reads a
backlog that a later merge in the series is about to change.

## Reviews

A review is handed off, never run through this session. Before a PR is marked ready, open a review
session for it as step 9 of the global `CLAUDE.md` says, running `review-code`, and
`review-adversarial` too when the PR touches auth, credentials, migrations or infrastructure. Give
the reviewer the PR and nothing from this session. The user reads the review's report in that
session and discusses it there, because a report relayed through another session loses what the
reviewer knew and could have explained. This session never reads, verifies, summarises or judges a
review's findings, and never starts a review as a worker. It tracks only the PR's state, such as
"review open in tab PR 123 (alice): review-code" or "review open in worktree pr-123-review-code",
"ready" or "merged", and picks the PR up again
when the user says its review is dealt with, or when the PR's own state shows it, such as a new
push or the PR marked ready.

## Every reply

1. **The table:** `# | Step | Status | Waiting on | Whose`, one row per step in order, in full every
   time, so a user returning from time away can find their place.
2. **Pending for you:** every action only the user can take, in full each time, never "see above",
   with the result to expect. Approvals and decisions go in Questions instead. A link must work as
   clicked: check a hand-built link against the target app's own rules for valid links before
   giving it.
3. **Questions** last, numbered, each with your recommendation and phrased so a bare "yes" has one
   meaning. They are about the top item only: a later item's question waits in this session until
   the item reaches the top, because what lands first can change its answer. With none, say so.

## Pace and timing

- Settle only the next unclear row. Fill in later rows as they get close.
- Do unblocked, approved work at once, without asking.
- Batch changes that restart the same deployment, so it restarts once. A batch works only when the
  pipeline folds back-to-back merges into one build and one rollout, so confirm that first.
- Never start a change while the previous one's rollout would be cut short by it. Cancelling a
  build that has not started rolling out, so a newer build carries both, is how a batch works.

## Watching

Schedule a check for anything you started that finishes later, as a one-shot `CronCreate` the way
the global `CLAUDE.md` describes. Once anything you started is running, open every reply with
**✅ All fine** or **🔴 Problem: ...**, so a user returning from time away sees the state at a
glance. Never revert or change anything deployed on your own: say what you would do and wait.

While work depends on an environment, check in each sweep that what serves there still holds every
PR the goal merged, by `merge-and-verify`'s rule for serving. When it doesn't, that is the top row:
hold every merge and every check that reads that environment, find out what replaced the build and
who deployed it, and bring that to the user. Another person's deploy is theirs to undo.

## State

There is no plan file. The state lives in the systems themselves (tracker, PRs, CI, deployments) and
in the table each reply repeats. A resumed session rebuilds the table by reading those systems
again. Workers are the exception: only the run folder's `workers.json` records them, so name the run
folder's path under the table in every reply.

Before a session ends with work unfinished, find what exists only in it: reasoning, discoveries and
decisions no ticket or PR records, and a worker's open question.
Draft where each belongs, such as a ticket comment for a change of approach, show each draft in
full, and post only what the user approves.

## Found work

Something found along the way that the outcome does not need becomes a proposed ticket, not work
done now. It joins the table only if the outcome needs it.

## Checks that catch real mistakes

- A pipeline or CI "success" is not proof the work ran. Check the step actually ran.
- Before reading sensitive data, check where the output of that read will go.
- A browser check that needs a login runs where the user can see it, or goes to them by hand with
  an exact link.
- A fact from an earlier check is checked again before it is repeated.
- When something fails, read why before assuming the obvious cause.

## Closing

Each task closes when its proof holds. At the end, offer a short list of what shipped, ready to
paste, with every ticket and PR linked.
