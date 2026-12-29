---
number: 024
status: accepted
date: 2026-12-29
---

# 024 — Claude Code's own hooks and status line start the saving of session logs

## Forced by

- Session logs have to be saved before Claude Code deletes them, on each Mac, without anyone
  starting it ([#451](https://github.com/ooloth/dotfiles/issues/451)).
- Claude Code deletes logs in the background after a session starts
  ([settings reference](https://code.claude.com/docs/en/settings-reference), read 2026-12-29). A
  Mac left unused for a month can therefore delete the last session's logs as soon as Claude Code
  is opened again, so that session has to be saved before the break.
- A save that never runs cannot report that it did not run.

## Decision

Claude Code starts each save: its hooks do when a turn finishes and when a session starts or ends,
and its status line does when the last save is old. Logs change only while Claude Code runs, so its
own events show when a save is needed. The hooks cover sessions with no status line, and the status
line warns when the saves it asks for do not finish.

## Rejected

- **A scheduled `launchd` job.** Its strongest case: it runs with no session open, and one session's
  settings cannot stop it. Rejected because it has to be installed on each Mac, where a hook works
  as soon as the settings file reaches it. Reverses if logs need saving on a Mac where Claude Code
  does not read these settings.
- **hub's daemon.** Its strongest case: it already runs unattended and reports its own health.
  Rejected because saving would then depend on another repo being installed and running on each Mac.
  Reverses if hub becomes the place that reads the saved logs.
- **Only when a session starts.** Its strongest case: one trigger, and deletion happens then too.
  Rejected because a session's own turns are not saved until another session starts. Reverses if
  Claude Code waits for its start hooks before it deletes anything.

## Risk

A change to the hooks or the status line in Claude Code can stop the saving. The status line warns
only in terminal sessions, so on a Mac used only through other apps nothing would show it. Moving
to a scheduled job later means installing one on each Mac. The saved logs would not change.

A session that runs no hooks, such as one started with `--bare`, is saved only when another session
starts a save ([headless docs](https://code.claude.com/docs/en/headless), read 2026-12-29).

## Revisit when

An analysis needs a session from after saving began and it is not in the saved folder, or another
job in this repo gets a schedule that runs on every Mac.

## Also update

Nothing else.
