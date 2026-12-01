---
name: use-orca
description: Everything that changes when a session runs inside Orca.app (ORCA_AGENT_SESSION_ID set), and which of Orca's own skills to load for each job. Read before every orca command, and whenever a session inside Orca is about to use a browser, start workers, create a worktree or open a session. Re-invoke each time.
allowed-tools: [Bash, Read]
---

When `ORCA_AGENT_SESSION_ID` is set, the session runs inside Orca.app on the user's Mac. Only the
points below change in Orca, along with the rule in the global `CLAUDE.md` against fencing
Markdown in Orca's chat, which lives there because it applies to every reply. Where a point below
names one of Orca's skills, that skill wins over the tool the global `CLAUDE.md` names for the same
job. Everything else in `CLAUDE.md` still applies. For an `orca` command run outside Orca, only
"Load Orca's skill for the job" applies.

## Load Orca's skill for the job

- **Worktrees, terminals, handing work to another agent, automations, Orca's browser:** the
  `orca-cli` skill. The review handoff is not a handoff in this sense; "Opening a new session"
  below covers it.
- **Workers whose results come back to you:** the `orchestration` skill.

`tools/orca/update.bash` installs both on every `u`, from the Orca build on the Mac. If either is
missing, `orca skills get orca-cli` or `orca skills get orchestration` prints the same guide.

## Browser

For anything a browser shows, use Orca's browser through the `orca-cli` skill instead of
`browser-automation-agent`.

## Workers

Fan code work out to Orca workers through the `orchestration` skill instead of `rex-orchestrator`
or Rex tabs. Searches and reads stay with your own subagents.

An Orca worker gets the same brief as an Agent-tool subagent under "Protect Your Context Window" in
the global `CLAUDE.md`: a named model, a bounded file list, its own scratch folder, and no workers
of its own. Its report is checked as "Validate What Subagents Tell You" says.

## Worktrees

Create a worktree with `orca worktree create`, as `orca-cli` describes, instead of
`git worktree add`, so Orca tracks it.

## Opening a new session

The review handoff and the factory's build stage pick tmux or Rex, and Orca sets neither `TMUX` nor
any Rex variable, such as `REX_BLOCK`. Orca's skills do not win here: until ooloth/dotfiles#342
gives them an Orca path, follow the global `CLAUDE.md` for that case, which is to open nothing and
give the user the command to run.
