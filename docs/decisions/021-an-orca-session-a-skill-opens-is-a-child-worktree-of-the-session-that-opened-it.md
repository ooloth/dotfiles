---
number: 021
status: accepted
date: 2026-12-12
---

# 021 — An Orca session a skill opens is a child worktree of the session that opened it

## Forced by

- [017](017-claude-tabs-open-in-the-session-that-launched-them.md): the sessions a session starts
  belong beside it. #342 asked whether that has an Orca equivalent.
- A prototype on 2026-12-12 showed that an Orca parent link only groups worktrees. A child's
  session sends nothing to its parent's session, and removing the parent's worktree with
  `orca worktree rm` succeeded while the child's session was working. That session finished, and
  the child's parent link became `null`.

## Decision

A session opened as [020](020-inside-orca-a-skill-opens-a-session-with-orca-worktree-create.md)
says gets a worktree of its own, created with `--parent-worktree active`, so Orca shows it beneath
the session that opened it. The opener's worktree can be removed once it has handed off.

## Rejected

- **`--no-parent`, a top-level worktree.** Its strongest case: a review is independent work that
  outlives the session that opened it, and Orca's help says `--no-parent` is for independent work.
  Rejected because the prototype showed the link costs nothing when the opener goes away, and
  without it nothing shows which session a review belongs to. Reverses if removing a parent ever
  stops, hides or removes its children.

## Risk

Only the CLI's output was read in the prototype. How Orca's sidebar shows a child whose parent was
removed was not looked at.

## Revisit when

An Orca update changes what removing a parent does to its children, or I stop wanting reviews shown
beside their sessions.

## Also update

- [x] `tools/agents/config/skills/use-orca/SKILL.md` — the opener's command
