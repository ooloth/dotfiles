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
  Codex's where Codex is installed, report `installed`.

Inside an Orca terminal pane, the hooks tell Orca whether the agent is working, idle or waiting.
The PreToolUse and PermissionRequest hooks also pass Orca's answer back to the agent, so a
permission prompt can be answered in Orca. When Orca doesn't answer, each waits as long as the
`max_time` Orca sets for that event in `~/.orca/agent-hooks/claude-hook.sh`. Outside
a pane each hook exits at once, except PostCompact, which runs Orca's hook script in every session
and exits there.

Orca writes the Claude hooks into `tools/claude/config/settings.json`, which already holds them, so
a Mac where they are installed shows no change. An Orca update that changes them shows as a diff to
review and commit. Reverting the file doesn't remove them, because Orca writes them again;
`orca agent hooks off` does.

Orca writes the Codex hooks into `~/.codex/hooks.json`, which stays on each Mac, and their trust
entries into `tools/codex/config/config.toml`. Each entry's key names the hooks file by absolute
path under this Mac's home folder, and the hook's position among the other hooks in that file, such
as herdr's and Rex's. On a Mac with another home folder or other hooks there, Orca adds entries
with other keys, which show as a diff in `config.toml`.

## What each Mac needs by hand

None of these has a file `u` can keep in step, so each Mac needs them by hand:

- After the first `u` installs Orca, open it once and run `u orca`, so the hooks step can reach it.
- Sign in to Orca, and connect GitHub, and Jira on the work laptop, for bots and automations.
- Choose Appearance settings.
- Set keyboard shortcuts. Orca keeps them in `~/.orca/keybindings.json`, but it saves that file by
  replacing it, which breaks a link into the repo, so the file stays on each Mac.
- At work, whether the Orca GitHub app may be installed on the org's repos, which event-driven bots
  need.
