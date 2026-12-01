---
name: use-orca
description: Everything that changes when a session runs inside Orca.app (ORCA_AGENT_SESSION_ID or ORCA_PANE_KEY set), and which of Orca's own skills to load for each job. Read before every orca command, and whenever a session inside Orca is about to use a browser, start workers, create a worktree or open a session. Re-invoke each time.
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
  `orca-cli` skill. The review handoff is not a handoff in this sense; "Opening a new session"
  below covers it.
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

Create a worktree for your own work on a branch with `orca worktree create`, as `orca-cli`
describes, instead of `git worktree add`, so Orca tracks it. A worker's checkout comes from
`worker-start`, as `orchestration` says. A skill that gives its own `git worktree add` command keeps
it, because `orca worktree create` has no detached mode and no path option. That covers the scratch
worktrees `commit`, `review-code` and `review-adversarial` make under `mktemp -d`, and the
factory's under `.claude/worktrees/`, whose path its build session needs.

## Opening a new session

The review handoff and the factory's build stage pick tmux when `TMUX` is set and Rex when
`REX_BLOCK` is set, and Orca's skills do not win here. Orca sets neither, though tmux run in an
Orca terminal sets `TMUX`, and then each opens a tmux window as usual. With neither set, the review
handoff opens nothing and gives the user the command to run, as step 9 of "Work in Small Steps" in
the global `CLAUDE.md` says, and the factory's build stage stops, as `factory-ticket-to-pr/plan.md`
says. ooloth/dotfiles#342 tracks giving both an Orca path.
