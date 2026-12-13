---
number: 020
status: accepted
date: 2026-12-12
---

# 020 — Inside Orca, a skill opens a session with `orca worktree create --agent claude`

## Forced by

- [#342](https://github.com/ooloth/dotfiles/issues/342): a session in Orca's chat sets neither
  `TMUX` nor `REX_BLOCK`, so step 9 of the global `CLAUDE.md` could only print the review's command
  for me to run.
- `orca worktree create --agent claude --prompt` makes a worktree, starts Claude in it as a chat or
  a terminal, as I set in Orca, and names it, in one command. Its `--json` reply says what started
  and whether the prompt arrived (`result.launch`), and a lost reply is retried with
  `--retry-launch` (`orca worktree create --help`, Orca build installed 2026-12-12).
- Run from a linked worktree, `--repo path:<that worktree>` fails with `repo_not_found`, and with
  no `--repo` Orca takes the repo from the folder it runs in (checked 2026-12-12).

## Decision

When neither `TMUX` nor `REX_BLOCK` is set, a session inside Orca opens a session a skill asks for,
such as the review in step 9, with `orca worktree create --agent claude`, run from its own
worktree with no `--repo`, as the `use-orca` skill gives it. Skills depend on the Orca CLI for
this.

## Rejected

- **An Orca terminal running `cc.bash`** (`orca terminal create --command`). Its strongest case:
  it is the same launcher tmux and Rex use, so the session gets `cc.bash`'s holds and could start
  in auto mode with `--unattended`, which would let the factory's build start in Orca. Rejected
  because it always opens a terminal, never the chat I choose in Orca. Reverses if the factory
  build in Orca needs it.
- **`orca agent launch` in the opener's own checkout.** Its strongest case: no new worktree to
  clean up. Rejected because the new session would commit in the checkout the opener commits in,
  and two sessions committing in one checkout take each other's changes.
- **Not yet: keep printing the command.** Rejected because nothing else in Orca reaches step 9's
  review without me.

## Risk

A session opened this way runs in Orca's permission mode and skips `cc.bash`, so it gets none of
`cc.bash`'s holds, such as keeping `PRIVATE_VERTEX_ONLY_REPOS` repos on Vertex AI. The chat that
opens it has none of them either. The factory's build stage still stops in Orca.

## Revisit when

Orca's launch takes a permission mode, `cc.bash`'s replacement (#371) can start sessions in Orca,
or the factory's build needs to run in Orca.

## Also update

- [x] `tools/agents/config/skills/use-orca/SKILL.md` — "Opening a new session"
- [x] `tools/claude/config/CLAUDE.md` — step 9 points Orca sessions at `use-orca`
