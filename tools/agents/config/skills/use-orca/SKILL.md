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

Before its first edit, a session not already in a worktree of its own creates one with
`orca worktree create --no-parent`, as `orca-cli` describes, instead of `git worktree add`, so Orca
tracks it, and works in it by its absolute path, because `EnterWorktree` asks before entering a
path outside `.claude/worktrees/`. In a repo that commits straight to its default branch, the
worktree's branch reaches it by the `git merge --no-ff` that "What a Commit Signal Covers" in the
global `CLAUDE.md` describes, which waits for its own signal. A worker's checkout comes from
`worker-start`, as `orchestration` says. A skill that gives its own `git worktree add` command keeps
it, because `orca worktree create` has no detached mode and no path option. That covers the scratch
worktrees `commit`, `review-code` and `review-adversarial` make under `mktemp -d`, and the
factory's under `.claude/worktrees/`, whose path its build session needs.

## Opening a new session

Step 9 of "Work in Small Steps" in the global `CLAUDE.md` checks `TMUX` first, and tmux run in an
Orca terminal sets it, so there the review opens in a tmux window as usual. When `TMUX` and
`REX_BLOCK` are both unset, a session a skill opens, such as that review, opens in a worktree of its
own, so no two sessions commit in one checkout:

```
orca worktree create --name <name> --no-parent --repo path:<repo root> --base-branch <base> --agent claude --prompt '<first prompt>' --json
```

`<name>` is the name the skill gives the session, such as `pr-123-review-code`, and Orca lists the
worktree under it. A PR's review starts from `origin/<PR branch>` and pushes any fix with
`git push origin HEAD:<PR branch>`, because the author's worktree keeps that branch checked out. A
review of commits with no PR starts from the newest commit under review, given by its hash, because
those commits may not be on `origin` or on the default branch yet. Confirm the worktree exists with
`orca worktree list`. Nothing removes it: the user removes it in Orca once done. A session started
this way runs in Orca's permission mode, so the factory's build stage, which needs `--unattended`,
stops, as `factory-ticket-to-pr/plan.md` says.
