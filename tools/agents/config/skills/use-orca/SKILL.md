---
name: use-orca
description: Everything that changes when a session runs inside Orca.app (ORCA_AGENT_SESSION_ID or ORCA_PANE_KEY set), and which of Orca's own skills to load for each job. Read before every orca command, and whenever a session inside Orca is about to use a browser, start workers, create a worktree, open a session or make its first edit. Re-invoke each time.
allowed-tools: [Bash, Read]
---

When `ORCA_AGENT_SESSION_ID` or `ORCA_PANE_KEY` is set, the session runs inside Orca.app on the
user's Mac. Only the points below change in Orca, along with the rule in the global `CLAUDE.md`
against fencing Markdown in Orca's chat, which lives there because it applies to every reply. Where
a point below names one of Orca's skills, that skill wins over the tool the global `CLAUDE.md` names
for the same job. Everything else in `CLAUDE.md` still applies. For an `orca` command run outside
Orca, only "Load Orca's skill for the job" applies.

## Load Orca's skill for the job

- **Worktrees, terminals, handing work to another agent, automations, Orca's browser:** the
  `orca-cli` skill. The review handoff, and a task handed on from the main checkout, are not
  handoffs in this sense; "Opening a new session" below covers both.
- **Workers whose results come back to you:** the `orchestration` skill.

`tools/orca/update.bash` installs both on every `u`, from the Orca build on the Mac. If either is
missing, `orca skills get orca-cli` or `orca skills get orchestration` prints the same guide.

## Browser

For anything a browser shows, use Orca's browser through the `orca-cli` skill, from a subagent, so
page snapshots stay out of your context. Use it instead of `browser-automation-agent`.

## Workers

Fan code work out to Orca workers through the `orchestration` skill instead of `use-rex`'s
`start_worker.py` or Rex tabs. Searches and reads stay with your own subagents.

An Orca worker gets the same brief as an Agent-tool subagent under "Protect Your Context Window" in
the global `CLAUDE.md`: a named model, a bounded file list, its own scratch folder, and no workers
of its own. Its report is checked as "Validate What Subagents Tell You" says.

Where Orca's `orchestration` guide says otherwise, this brief wins: pass the brief's model with
`--model`, using the provider's id for it, and start a worker that changes code with
`--worktree new-child`, so no two workers commit in one checkout. Tell every subagent not to start
Orca workers, as it is told not to spawn subagents.

## Worktrees

A session inside Orca changes files only in a worktree that is not its repo's main checkout, so no
session commits in the checkout the others start from. The main checkout is the one where
`git rev-parse --git-dir` and `git rev-parse --git-common-dir` print the same path. A session
started there reads, answers questions and reviews as usual. Before its first edit or commit, it
hands the task to a new session in a new Orca worktree, opened as "Opening a new session" below
says, with `origin/<default branch>` as `<base>`, after `git fetch origin <default branch>`, a name
for the task as `<name>`, and the task and anything it has worked out in the first prompt. The base
is `origin`'s branch, not the local one, because the local default branch can be behind `origin` or
hold commits nobody pushed, and the new branch would start with them. Then it stops and names the
worktree. It does not make a worktree and keep working, because a running session cannot move into
an Orca worktree: each Bash call starts again in its first folder, and `EnterWorktree` enters
without asking only folders under `.claude/worktrees/`, which Orca does not list.

Landing does not touch the main checkout either. In a repo that lands work by merge, the
worktree's branch reaches its default branch once the user gives the merge signal, as "What a
Commit Signal Covers" in the global `CLAUDE.md` describes: a merge in a `mktemp -d` worktree of a
freshly fetched `origin/<default branch>`, then `git push origin HEAD:<default branch>`. The main
checkout's default branch stays where it was until someone brings it up to date. In the dotfiles
repo, `~/.claude/` links into the main checkout, so a merged edit takes effect only after
`git -C <main checkout> merge --ff-only origin/<default branch>`.

A worker's checkout comes from `worker-start`, as `orchestration` says. A skill that gives its own
`git worktree add` command keeps it, because `orca worktree create` has no detached mode and no
path option. That covers the scratch worktrees `commit`, `review-code` and `review-adversarial`
make under `mktemp -d`, and the factory's under `.claude/worktrees/`, whose path its build session
needs.

## Opening a new session

Step 9 of "Work in Small Steps" in the global `CLAUDE.md` checks `TMUX` first, and tmux run in an
Orca terminal sets it, so there the review opens in a tmux window as usual. When `TMUX` and
`REX_BLOCK` are both unset, a session a skill opens, such as that review, opens in a worktree of its
own, so no two sessions commit in one checkout:

```
orca worktree create --name <name> --parent-worktree active --base-branch <base> --agent claude --prompt '<first prompt>' --json
```

Run it from the session's own worktree, with no `--repo`: Orca takes the repo from there, and
`--repo path:` names only a repo's main checkout. `<name>` is the name the skill gives the session,
such as `pr-123-review-code`. Orca lists the new worktree under it, beneath the session that opened
it, and never reports the new session back to that one. Removing the opener's worktree later leaves
the new session running, as a worktree with no parent. A PR's review starts from
`origin/<PR branch>`, after `git fetch origin <PR branch>`. A review of commits with no PR starts
from the newest commit under review, given by its hash, because those commits may not be on
`origin` or on the default branch yet. The first prompt holds no single quote.

The `--json` reply says whether the session started: `result.launch.outcome.kind` is `structured`
for a chat or `terminal`, and `result.launch.prompt.outcome` says whether the first prompt arrived.
After a lost reply, run the same command again from the same folder with
`--retry-launch <operationId>` from the error, never as a fresh launch, which would open a second
session. `--parent-worktree active` names the Orca worktree that holds the folder the command runs
in. Nothing removes the worktree: the user removes it in Orca once done. A session started
this way runs in Orca's permission mode, so the factory's build stage, which needs `--unattended`,
stops, as `factory-ticket-to-pr/plan.md` says.
