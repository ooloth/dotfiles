---
number: 004
status: accepted
date: 2026-10-20
amended: 2026-12-06
---

# 004 — `u` checks only what would make an update fail, and prints no warnings

## Forced by

`features/update/gcloud-auth.bash` was added on 2026-09-04 (`64e96281`) because Vertex AI
sessions fail silently once gcloud's application-default credentials expire. It runs inside `u`
as a reminder, not because `u` needs the credentials. The maintainer misses warnings in a long
run and wants `u` to report only failures that bear on `u`. The Vertex AI failure belongs where
it happens, in the `cc` alias on the work laptop.

## Decision

A prerequisite check exists only for a dependency that would make one of `u`'s updates fail.
When it fails, it is an error that stops the run (decision 003), never a warning that lets the
run carry on. Concerns outside `u`, such as credentials only a coding session needs, are checked
where they are used.

The gcloud credentials check passes this test only because uv needs them on the work laptop. It
therefore moves to `tools/uv/preflight.bash`, guarded by `is_work`, and
`features/update/gcloud-auth.bash` is removed.

## Rejected

- **Keep reminders in `u` as warnings that do not count as failures.** The maintainer misses
  them in a long run, so a warning does not do the job it exists for. This reverses if `u` gains
  a short summary that the maintainer reads every time.
- **Keep reminders in `u` as errors.** An expired token that no update needs would then block
  every update. This reverses if the reminder's concern becomes a real dependency of an update,
  which is what happened to the gcloud check through uv.

## Risk

A concern that used to be caught by running `u` is now caught only where it is used. The
credentials Vertex AI needs stop being checked by `u` the day uv no longer needs them, so `cc`
has to check them itself.

## Revisit when

A failure that `u` used to catch starts surfacing late somewhere else.

## Also update

- [x] `features/update/gcloud-auth.bash` is removed, and `features/update/tools.bash` no longer
  lists it
- [x] the `cc` alias checking gcloud credentials on the work laptop is dropped (see the addendum;
  the 2026-11-05 addendum reverses this)

## Addendum (2026-10-20) — the `cc` check is dropped

The maintainer chose not to add a gcloud credentials check to the `cc` alias. Nothing checks
those credentials before a Claude session starts, so a session that needs them finds out when a
`gcloud` command fails. `ccy-vertex` (now `cc-vertex`) in `tools/claude/shell.zsh` then still
checked them before starting a Vertex AI session.
The 2026-11-05 addendum below reverses this: `cc`, `ccc` and `cc-vertex` all run `auth`.

## Addendum (2026-11-05) — `cc` checks the Google login again

The maintainer chose to have `cc`, `ccc` and `cc-vertex` on the work laptop check the work logins
before a session starts, which reverses the addendum above. Each runs `auth` (`features/auth/`),
which checks the Google, Spacelift and Argo CD logins at once and opens a browser login only for
each one whose check says it has expired. A check that can't reach its service opens nothing (the
2026-11-18 addendum below narrows this to a run's first check), and the session starts whatever the
checks find. With every login valid, the checks add about a second to each start. Skipping them for
a few minutes after a run that found every login valid was considered and not taken, since a second
is acceptable.

## Addendum (2026-11-18) — a login found expired opens even when the next check can't tell

Runs that start together share the logins through a lock, and a run checks each expired login again
once it holds the lock. When that check can't tell whether the login is still expired, because it
can't reach the service or takes longer than 10 seconds, `auth` still opens the browser login if the
run got the lock without waiting, because its first check already found the login expired. A browser
login nobody needed shows on screen and Ctrl-C stops it, while a session that starts with an expired
login says nothing. A run that waited for another run's logins opens nothing in that case and says
it couldn't check, since the run before it has just tried that login, and opening it again in every
waiting run would ask for the same login once per session. A check that can't reach its service
still opens nothing when it is the run's first check, as the addendum above says.

## Addendum (2026-11-18): a run that can't set up the lock logs in without sharing

When the lock can't be set up, because its folder or file can't be created or the file system
refuses the lock, `auth` says why and logs in without sharing the logins with other runs. The
lock only stops two runs opening the same login, and a session that starts with an expired login
says nothing, while a second browser login shows on screen. Runs that log in this way can also
reset Argo CD's default context while another run's `argocd login` writes the same config file.

## Addendum (2026-12-01): `u` fails when Rex's agent files are out of date

`tools/rex/update.bash` fails `u` when an item `rex skill setup` installed for an agent Rex
found is anything but current or unsupported. A stale skill or hook makes no update fail, so by
the decision above it belongs where it is used. The maintainer chose to keep it in `u`, because
those files are agent config this repo tracks, a newer Rex can leave them behind with nothing
else to say so, and `u` is the run read after every update. It does not block the other updates:
`u` carries on and exits 1 at the end, as for any failed update. The fix is to run
`rex skill setup` and commit what it changes.

## Addendum (2026-12-06): `u` fails when a Rex rule in `init.lua` is not in force

`tools/rex/update.bash` also fails `u` when `rex config check` on the checkout's `init.lua` reports
a warning or error, or leaves a resume rule out. A mistake in a change to a built-in rule leaves out
the whole built-in rule with a warning
([Resume Rules](https://www.superlogical.com/rex/docs/customize/resume-rules#debugging), read
2026-12-06), and `rex config check` exits 1 only for an error (its `--help`, read 2026-12-06), so
after the next server restart every Claude Code pane would come back as a plain shell with nothing
having said so. The addendum above applies for the same reasons: its resume rules decide how agent
sessions come back, and the repo tracks them, and `u` is the run read after every update. It does
not block the other updates.
