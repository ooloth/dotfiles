---
number: 018
status: accepted
date: 2026-12-12
amended: 2026-12-12
---

# 018 — The uv project names PyPI as its index, and the checks start it with `--locked`

## Forced by

[Decision 008](008-the-repos-python-is-one-uv-project-at-the-repo-root.md) commits one `uv.lock`
for the repo's Python, and [#204](https://github.com/ooloth/dotfiles/issues/204) creates it, with
ruff, ty and the packages ty resolves as its first dependencies. Every machine that runs `check`
installs from that lock: this Mac, CI, Amp orbs and the work laptop. The work laptop's user-level
`~/.config/uv/uv.toml` names the work Artifact Registry as uv's only default index, which needs a
gcloud login and is a private value this public repo cannot hold
([public repo invariant](../invariants/public-repo.md)). The findings in
[what-command-starts-the-repos-python.md](https://github.com/ooloth/dotfiles/blob/388dfd23/docs/questions/what-command-starts-the-repos-python.md),
measured on the work laptop on 2026-11-02, show how each way of sharing a lock behaves there.

The properties, from the moments a lock is made, read and installed from:

- **Every machine installs the same versions**, so a check that passes on one passes on the others.
- **A lock out of step with `pyproject.toml` stops the check that reads it**, on the machine where
  the change was made, before it is committed to `main`. This repo lands work on `main` by a merge,
  without a PR, so CI sees a change only after it is there.
- **`uv.lock` names no private index**, on whichever machine it was made.
- **`check` installs the project on a work laptop before gcloud is logged in.**
- **Making or updating the lock needs no flag a person must remember**, such as `--no-config`.

## Decision

`pyproject.toml` names PyPI as the project's default index in `[[tool.uv.index]]`, and every check
that runs a tool from the project, ruff, ty and pytest so far, starts it with `uv run --locked`. A
project setting outranks the work laptop's user-level `uv.toml`, so a lock made there records PyPI
(measured 2026-11-02), and `--locked` holds on every machine: a stale lock stops the first check
that runs, with uv's hint to run `uv lock`. The lock's `files.pythonhosted.org` URLs install
without gcloud's credentials (measured 2026-11-02, with them hidden).

Two settings sit in `pyproject.toml` for the same reason. `exclude-newer = "7 days"` refuses
packages uploaded in the last seven days, so a compromised release is likely pulled before a lock
picks it up; set in one machine's `uv.toml` instead, it changes what that machine resolves and
breaks `--locked` everywhere else (measured 2026-10-29). `required-version` names the oldest uv that
reads this lock, so an older uv stops with a message rather than misreading it.

Network is the only resource this binds. CPU, memory and storage don't: the lock holds a few dozen
packages, and `--locked` adds a check of the lock that took under a second in every run of `check`.

## Rejected

- **Start with `--frozen` and catch a stale lock in CI with `uv lock --check`.** It installs the
  same lock everywhere, and needs no project index. It is rejected because a stale lock is caught
  only in CI, after the commit is on `main`. It reverses if work here moves to pull requests, where
  CI runs before the change lands.
- **Commit no `uv.lock`, pinning ruff and ty with `==` in `pyproject.toml`.** Each machine locks
  against its own index, so the work laptop keeps its single managed index. It is rejected because
  the tools' own dependencies go unpinned, so two machines can check with different versions. It
  reverses if a dependency stops being public, which would take PyPI off the work laptop.
- **`--locked` with a shared lock and no project index.** It is rejected because it fails on the
  work laptop: a lock made against PyPI reads as out of date wherever uv's default index is another
  host (measured 2026-10-29 and 2026-11-02).

## Risk

The project's packages resolve from public PyPI on the work laptop too, by the maintainer's
permission, which covers only public packages (recorded in the question's findings). An internal
package added later would resolve its name from PyPI, which is the name collision the work
laptop's single index guards against, and nothing checks for it: whoever adds a dependency confirms
it is public.

If the work laptop's managed config moves to a `UV_*` environment variable, it outranks the project
and `--locked` fails there (measured 2026-10-29).

## Revisit when

The project needs a package that is not public, the work laptop's uv config moves to an environment
variable, or work here moves to pull requests.

## Also update

- [x] `what-command-starts-the-repos-python.md` says how `uv.lock` is shared is settled here
- [x] `CONTRIBUTING.md` says ruff and ty install from PyPI on a work laptop

## Addendum (2026-12-12) — where the project's settings reach

> Since decision 001's 2026-12-12 addendum, the tests run in the project itself rather than with
> `--no-project --isolated`, so these settings reach them as the project's own.

uv applies `[tool.uv]` from the `pyproject.toml` above a script's own path, whatever directory it
starts from. So PyPI as the index, the 7-day hold and `only-managed` reach every file under the
checkout that uv runs by path: the tests, run with `--no-project --isolated`, and every script
started by its repo path, such as the status line, the hooks in `settings.json` and the `auth` and
`secret` aliases (measured 2026-12-12 with uv 0.13.13). A script started through a symlinked path,
such as `~/.claude/skills/<skill>/scripts/<file>`, gets none of them. The Risk above therefore
covers every package a test or a script's header names, not only the project's: whoever adds one
confirms it is public.

The hold applies to Dependabot's security updates too, so a fix released in the last week does not
lock until it is a week old. To take one sooner, name it in `exclude-newer-package` with a date
after its upload, and remove the entry once the release is a week old.

A stale lock stops `check`, which the `commit` skill runs before every commit. A commit made outside
it, such as in lazygit, can land a stale lock on `main`, where CI's first check stops on it.
