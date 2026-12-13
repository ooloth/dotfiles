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
- A Claude Code session cannot move to another folder once started: each Bash call starts again in
  its first folder, and `EnterWorktree` asks before entering a path outside `.claude/worktrees/`. A
  session that made a worktree and worked in it by absolute path left its checks, `git status` and
  `wrap-up-codebase` reading the shared checkout (review of `87756ccb`, 2026-12-12).
- Orca opens each new worktree with its session already inside it.

## Decision

Every Orca session that changes files starts in a worktree that is not its repo's main checkout. A
session started on the main checkout reads, answers and reviews there, but asks me to open the task
in a new Orca worktree before its first edit or commit, rather than making one itself. The
`use-orca` skill states the rule, and the message `tools/claude/orca_chat_context.bash` prints when
an Orca chat starts repeats it.

## Rejected

- **The session makes a worktree before its first edit and works in it by absolute path.** Its
  strongest case: I never have to open anything, the session carries on. Rejected because the
  session's checks and reads then run in the shared checkout without anyone noticing. Reverses if
  Claude Code can move a running session into any folder.
- **A hook that blocks edits on the main checkout.** Its strongest case: it holds whether or not
  the session read the rule. Rejected for now, by my choice, in favour of the written rule and the
  chat-start message. Reverses if a session in Orca edits the main checkout anyway.

## Risk

Nothing enforces the rule: a session that skips `use-orca` and the chat-start message can still
edit the main checkout. A dotfiles edit made in a worktree takes effect in `~/.claude/` only after
its branch is merged into `main`, which waits for its own signal.

## Revisit when

A session in Orca edits a main checkout, or Claude Code can move a running session into any folder.

## Also update

- [x] `tools/agents/config/skills/use-orca/SKILL.md` — "Worktrees"
- [x] `tools/claude/orca_chat_context.bash`
- [x] `tools/claude/config/CLAUDE.md` — the `orca` bullet and the Shell rule on editing config
