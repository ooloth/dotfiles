# CLAUDE.md

This file provides Claude-specific guidance when working with this dotfiles repository.

For general project information, installation instructions, and usage details, see the
[README](./README.md).

## Uphold Project Invariants

Before designing, writing, or editing any code — invoke the `uphold-project-invariants` skill. It
loads this repo's own `docs/invariants/`, `docs/standards/` and accepted `docs/decisions/`. This is
in addition to the global `uphold-standards` skill, not instead of it: that one carries portable
engineering guidance, this one carries what is true only here. It is a project skill, so only a
Claude Code session started in this repo can invoke it. Any other agent reads
`.claude/skills/uphold-project-invariants/SKILL.md` and follows it.

## No Private Values

This repository is public. No file, path, commit message, issue or pull request text names a
private value, and [docs/invariants/public-repo.md](docs/invariants/public-repo.md) lists what
counts as one. An example uses made-up names, such as `alice` or `example-repo#123`, never a value
copied from a real session.

A value a tool needs lives in the ignored `private.env` as a `PRIVATE_*` key, listed in
`private.env.example`.

## Folder Structure

See README.md for the overview. Key points for Claude:

- Each tool lives in `tools/{tool}/`, with its config in `config/` and, where it needs them, a
  `Brewfile`, `install.bash`, `update.bash`, `preflight.bash`, `link.bash`, `uninstall.bash`,
  `shell.zsh` and a `tests/` folder, and any scripts the tool runs, such as `cc.bash` and
  `statusline.py`.
  `tools/@new` is the template, `tools/README.md` explains the approach, and `tools/eza/` or
  `tools/logcli/` show a brew formula with no config.
- Workflows that span tools live in `features/{feature}/`, as scripts with a `shell.zsh` that
  defines their aliases. A new script that is run is written in Python, per decision 007, except
  the ones `CONTRIBUTING.md` names; most existing ones are still bash.
- `u` runs `features/update/tools.bash`. It first runs `features/update/preflight.bash`, which
  checks every tool's `preflight.bash` and stops `u` if one fails. Then it sets executable
  permissions (`features/update/mode.bash`), updates the symlinks
  (`features/update/symlinks.bash`), runs the `update.bash` of uv, node, claude and homebrew in
  that order, and then every other tool's `update.bash`. Last, it runs
  `features/check/dotfiles.bash`. A failed update doesn't stop the others, and `u` exits 1 at the
  end when any update or that check failed. The `symlinks` alias runs only the symlink step.
- First-time setup on a new Mac is `features/setup/setup.zsh`, which sources the zsh scripts in
  `features/install/zsh/`, several of them under `deprecated/`. #127 replaces it, in Python except
  where decision 007 keeps shell. How a fresh Mac gets uv and Python before that first script is
  still an open question in `docs/questions/`. The `wip/` folders, such as `features/setup/wip/`
  and `tools/tmux/wip/`, are drafts that #127 reviews and deletes. Nothing runs them, and some no
  longer work: `tools/tmux/wip/install.bash` calls `install_tpm`, which only
  `tools/tmux/wip/utils.bash` defines.

### Symlink Management

**Important for Git commits**: `~/.claude/` holds symlinks into this repo. `CLAUDE.md`,
`settings.json` and `agents` come from `tools/claude/config/`, and `skills` and `standards` come
from `tools/agents/config/`. To change global Claude settings, edit and commit the repo copy, such
as `tools/claude/config/CLAUDE.md`. The status line script, `tools/claude/statusline.py`, sits
beside `config/`, where `docs/invariants/tools.md` puts every script another program runs by its
repo path.

The symlink creation logic is in `features/update/symlinks.bash`, run by
`features/update/tools.bash` and by the `symlinks` alias. `features/setup/setup.zsh` sources the
deprecated `features/install/zsh/deprecated/symlinks.zsh` instead.

### Claude Development Workflow

When making changes to this repository:

1. **Update all relevant README.md files** after making any user-facing changes
1. **Update all relevant project-level CLAUDE.md files** after clarifying any Claude-specific
   workflows

Work on this repository is tracked in its GitHub Issues, with open questions in `docs/questions/`.
Work in this repository is committed straight to `main`, with no pull request, so the global step
that opens a draft PR and starts its review does not apply here. The review it exists for still
does: after a session's last commit, a fresh session runs `review-code` on that session's commits,
named by hash, before the session hands off. A session whose commits answer that review's findings
starts no further review, as the global rule that a change gets one review round says.

### Testing and Verification

- The commands that check a change, and how to run what you changed, are in
  [CONTRIBUTING.md](CONTRIBUTING.md). Read it before running anything, and run every check it lists
  before reporting a change as done, except the test suite for a change the `commit` skill's
  `check_unread.py` lets skip it.
- Search with `git grep` or the Grep tool. A plain `grep -r` also reads the other sessions'
  worktrees under `.claude/worktrees/`, which hold older copies of these files.
