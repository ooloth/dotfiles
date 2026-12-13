---
number: 022
status: accepted
date: 2026-12-12
---

# 022 — In Orca, a session changes files only outside its repo's main checkout

## Forced by

- Sessions that commit in one checkout take each other's changes, and one switching branches moves
  the rest onto its branch, with no warning (`agent-harness.md` in the standards: a session starts a
  branch in a worktree of its own).
- A running Claude Code session cannot move into an Orca worktree: each Bash call starts again in
  its first folder, and `EnterWorktree` enters without asking only folders under
  `.claude/worktrees/`. A session that made a worktree and worked in it by absolute path left its
  checks, `git status` and `wrap-up-codebase` reading the shared checkout (review of `87756ccb`,
  2026-12-12).
- Orca opens each new worktree with its session already inside it, and `use-orca`'s opener starts
  one with a first prompt
  ([020](020-inside-orca-a-skill-opens-a-session-with-orca-worktree-create.md)).
- Git lets only one worktree hold the default branch, so a branch lands by a merge in the main
  checkout.

## Decision

Every Orca session that changes files works in a worktree that is not its repo's main checkout. A
session started on the main checkout reads, answers and reviews there. Before its first edit or
commit, it hands the task to a new session in a new Orca worktree, with the task and what it has
worked out in the first prompt, and stops. Landing is the one step that happens on the main
checkout: once I give the merge signal, `git merge --no-ff <branch>` there, then a push of the
default branch. The `use-orca` skill states the rule, and the message
`tools/claude/orca_chat_context.bash` prints when a session starts in Orca repeats it.

## Rejected

- **The session makes a worktree before its first edit and works in it by absolute path.** Its
  strongest case: the session carries on with its context. Rejected because the session's checks
  and reads then run in the shared checkout without anyone noticing. Reverses if Claude Code can
  move a running session into any folder.
- **The session makes a worktree under `.claude/worktrees/` and enters it with `EnterWorktree`.**
  Its strongest case: the session moves without asking and keeps its context, as the global
  `CLAUDE.md` already does outside Orca. Rejected because Orca does not list that worktree, so the
  work and the reviews it opens would not show in Orca. Reverses if Orca lists such worktrees as
  its own.
- **The session asks me to open an Orca worktree.** Its strongest case: nothing starts without me.
  Rejected because the session can open it with one command, and asking costs me a step every
  time.
- **A hook that blocks edits on the main checkout.** Its strongest case: it holds whether or not
  the session read the rule. Rejected for now, by my choice, in favour of the written rule and the
  chat-start message. Reverses if a session in Orca edits the main checkout anyway.

## Risk

Nothing enforces the rule: a session that skips `use-orca` and the start message can still edit the
main checkout. The new session gets only the first prompt, not the old session's history, so what
the prompt leaves out is lost. A dotfiles edit made in a worktree takes effect in `~/.claude/` only
after its branch is merged into `main`, which waits for its own signal.

## Revisit when

A session in Orca edits a main checkout, or Claude Code can move a running session into any folder.

## Also update

- [x] `tools/agents/config/skills/use-orca/SKILL.md` — "Worktrees"
- [x] `tools/claude/orca_chat_context.bash`
- [x] `tools/claude/config/CLAUDE.md` — the `orca` bullet, the Shell rule on editing config, and
  the push after a landing merge
