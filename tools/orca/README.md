# orca

[Orca](https://orca.dev) runs coding agents in worktrees, chats and terminal panes, and hosts bots
that act on schedules and GitHub, Slack and Linear events.

## What `u` sets up

- **The app and its CLI:** the `Brewfile` installs the cask, which also links `orca` into
  Homebrew's `bin`.
- **Orca's own skills:** `update.bash` installs `orca-cli` and `orchestration` from the Orca build
  on the Mac into `~/.agents/skills`, where `.gitignore` keeps them out of the repo. It fails when
  the install fails or leaves a copy stale.
- **Agent status hooks:** `update.bash` turns on Orca's status hooks and fails unless Claude's, and
  Codex's where Codex is installed, report `installed`. The hooks tell Orca whether an agent in an
  Orca terminal pane is working, idle or waiting. Orca writes them into
  `tools/claude/config/settings.json` and, with trust entries, `tools/codex/config/config.toml`,
  which already hold them, so a Mac where they are installed shows no change. An Orca update that
  changes them shows as a diff to review and commit. Outside an Orca pane each hook exits at once.
- **Keybindings:** `link.bash` links `config/keybindings.json` to `~/.orca/keybindings.json`. Orca
  writes that file when a shortcut changes in its settings, so the change lands in the repo.

The Codex trust entries name the hooks file by absolute path under this Mac's home folder. On a Mac
with another home folder, Codex adds its own entries, which show as a diff in `config.toml`.

## What each Mac needs by hand

Orca keeps these in its own database on each Mac, with no file or command to set them from:

- Open Orca once before the first `u`, so `orca agent hooks` can reach it.
- Sign in to Orca, and connect GitHub, and Jira on the work laptop, for bots and automations.
- Choose Appearance settings.
- At work, whether the Orca GitHub app may be installed on the org's repos, which event-driven bots
  need.
