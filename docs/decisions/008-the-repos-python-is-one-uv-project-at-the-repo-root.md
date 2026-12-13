---
number: 008
status: accepted
date: 2026-10-25
amended: 2026-12-12
---

# 008 — The repo's Python is one uv project at the repo root

## Forced by

[Decision 007](007-scripts-that-are-run-are-written-in-python.md) moves every script that is run
to Python, and those scripts share helpers today: about 90 files source `tools/bash/utils.bash`.
The 2026-10-19 spike in the
[question this answered](https://github.com/ooloth/dotfiles/blob/f923e2e55c6ac92cadf63f62b2e9c5829e5cf29e/docs/questions/how-should-this-repos-python-be-set-up-and-bootstrapped.md)
ported `update_and_symlink`, which four `update.bash` files call, and needed a shared
`brew_formula` helper to do it. Today the repo has no `pyproject.toml`: ruff and ty run through
`uv run --with` at versions pinned in `scripts/checks/versions.bash`, and each test file is its
own uv script with its own dependencies.

## Decision

One `pyproject.toml` and `uv.lock` at the repo root hold the dependencies and settings for all of
the repo's Python: the package that scripts and tests import, and the dev tools ruff, ty and
pytest that `check` runs over it. The maintainer pointed at `~/Repos/ooloth/agency-1` and
[ooloth/media](https://github.com/ooloth/media) as the setups to follow.

This settles the layout only. How a fresh Mac gets uv and Python before the first script needs
them, and what command starts the Python while both languages run, stay open in the
[bootstrap question][boot] and the [transition question][transition].

## Rejected

- **Single-file uv scripts with inline dependencies.** Each runs with no project around it. It is
  rejected because one script cannot
  import another, so helpers shared across tools, such as the spike's `brew_formula`, would be
  copied into every script that uses them. It reverses if the ported scripts turn out to share
  nothing.
- **Not yet.** Each test keeps running as its own uv script until #204 creates the root project. It
  is rejected because every sub-issue of the Python migration needs the shared config first, and the
  migration has started.

## Risk

The project needs uv and a Python before anything in it runs. On a personal Mac uv downloads
Python from `releases.astral.sh`. On a fresh work laptop that is unverified, and if it fails
before gcloud is logged in, setup's first step has to get Python some other way.

## Revisit when

The work-laptop check in the bootstrap question shows that a fresh work laptop cannot get
Python before `u` first runs, or the ported scripts turn out to share no code.

## Also update

- [x] what is still open is split into the two questions named above
- [x] `CONTRIBUTING.md` describes the project's commands once it exists

## Addendum (2026-11-05) — Python written before the root project exists

The root project is not built yet ([#204](https://github.com/ooloth/dotfiles/issues/204)). Until
it is, a new Python script is a single-file uv script with its dependencies in an inline header,
as `tools/github/repo_settings.py` and the test files are, and it moves into the project with the
rest of the repo's scripts when #204 lands. The rejection of single-file uv scripts above
describes the layout the repo is moving to, not a rule that scripts written before then break.

## Addendum (2026-12-12) — the project exists, and holds only the check tools so far

> Superseded in part: the tests now run in the project too, with their packages in the `dev` group
> (decision 001's 2026-12-12 addendum).

[#204](https://github.com/ooloth/dotfiles/issues/204) created the root `pyproject.toml` and
`uv.lock`. They hold only ruff, ty and the packages ty resolves imports from, with no package of
the repo's own code yet, and
[decision 018][d018]
says how the lock is shared. Scripts keep their inline headers and still run on their own, and the
tests still run outside the project. Whether skill scripts share code through the project, or each
skill folder stays self-contained, is open on
[#203](https://github.com/ooloth/dotfiles/issues/203), so the 2026-11-05 addendum's move of scripts
into the project waits on that answer. The next addendum settles it.

[boot]: ../questions/how-does-a-fresh-mac-get-uv-and-python-before-the-first-script-needs-them.md
[transition]: https://github.com/ooloth/dotfiles/blob/388dfd23/docs/questions/what-command-starts-the-repos-python.md
[d018]: 018-the-uv-project-names-pypi-and-the-checks-start-it-with-locked.md

## Addendum (2026-12-12) — skill scripts join the project and share code through it

[#203](https://github.com/ooloth/dotfiles/issues/203) asked whether skill scripts share code
through the project, or whether each skill folder stays self-contained with its own inline header.
They join the project, as this record's decision already says of all the repo's Python.
[Decision 019][d019] says how they are started.

The ported scripts share code, so this record's reason to revisit has not come. Measured on
2026-12-12 over the 36 scripts outside tests and `@archive`: `gh_json` is copied into 4 of them and
the copies already differ, one script defines the `Ok`/`Err` pair, and six headers ask for
`pydantic` three different ways. No header sets `exclude-newer`, no header is locked, and Dependabot
does not read them ([dependabot-core#11946][dependabot], which asks for it, is open). The pins
use-jira's backlog script needs sit in its header, in `tests.bash` and in the dev group, held equal
only by a hand-written test. A self-contained folder was worth keeping
only so a skill could run without this repo, and every machine that runs the skills has it: the
maintainer is their only user, on a Mac the skills are links into the install checkout, and an Amp
orb clones the repo.

Code that two or more scripts share lives in the project's package, grouped by the service it
calls, such as GitHub, git or Jira. Each script's entry point stays in its skill's folder beside
`SKILL.md`, so a change to one skill still touches one folder. That layout was decided on the spot:
moving a file later is a rename, it hides no silent harm, and it closes no option.

**Rejected:**

- **Keep the headers, and have each one name a shared package by a relative path.** A spike on
  2026-12-12 showed it works: a script started from another directory imported the package, offline
  once cached, and saw edits to it. It is rejected because every script's packages stay unlocked and
  unseen by Dependabot. It reverses if uv locks a script's header in a file Dependabot updates.
- **Move whole scripts into folders by service.** It is rejected because a skill's instructions and
  its scripts would sit in two places. It reverses if scripts come to serve several skills each.
- **Not yet, until a helper is copied into three skills,** the trigger #203 named. It is rejected
  because the unlocked, uncooled packages are there now, whatever the copy count.

This reverses if a skill has to run on a machine that does not have this repo.

[d019]: 019-the-repos-python-is-started-by-file-path-through-the-root-project.md
[dependabot]: https://github.com/dependabot/dependabot-core/issues/11946
