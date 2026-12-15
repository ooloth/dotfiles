---
number: 017
status: accepted
date: 2026-12-01
---

# 017 — Claude tabs open in the session that launched them

## Forced by

- I arrange Rex with its tabs along the top, so a session reads as one row of tabs, and the tabs a
  session starts belong beside it. [011](011-claude-tabs-open-in-their-repositorys-rex-session.md)
  put them in their repository's `Workers (<repo>)` session, away from the tab that asked for them.
- hub now opens its tabs in the TUI's own session, labelled with the project
  ([hub 035](https://github.com/ooloth/hub/blob/main/docs/decisions/035-hubs-rex-tabs-open-beside-the-tui-and-name-their-project.md)),
  so hub no longer finds or shares the launcher's tabs, which was 011's reason for matching hub's
  sessions.
- Rex sets `REX_BLOCK`, the pane's id, in every pane, and `REX_BLOCK=<pane> rex whoami --json` names
  the session that holds that pane now, even after its tab moves to another session. Rex refuses a
  pane's id given as `-s` (read 2026-12-03, rex 0.1.0-preview.16).

## Decision

A Claude tab opened without an explicit session goes in the session that holds the pane the
launcher runs in. `claude-tab.bash` asks `rex whoami` for that session through `$REX_BLOCK`, opens
the tab there with `--focus=false`, and prints the session it used. It never looks up or creates a
session. A caller names another session with `-s`.

This supersedes 011.

## Rejected

- **Tabs in their repository's session (011).** Its strongest case: every checkout of a repository
  keeps its tabs in one place, shared with hub. Rejected because with tabs along the top, finding
  a tab means switching sessions, and hub no longer shares those sessions. Reverses if I go back
  to a session sidebar.

## Risk

The skills label tabs `PR <n> (<author>): <activity>`, which names no repository, so one session
can hold two repositories' tabs with the same label. A tool that finds a tab by its label can then
take one for the other. `monitor-prs` is the only one, and it is being retired
([#352](https://github.com/ooloth/dotfiles/issues/352)).

## Revisit when

A tool other than `monitor-prs` looks tabs up by label, or I go back to a session sidebar.

## Addendum (2026-12-15) — monitor-prs archived

`monitor-prs` was archived in [#352](https://github.com/ooloth/dotfiles/issues/352), so nothing in
this repo looks tabs up by label and the Risk above no longer applies.
