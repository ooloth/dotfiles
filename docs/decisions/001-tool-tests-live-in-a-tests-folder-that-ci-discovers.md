---
number: 001
status: accepted
date: 2026-10-20
amended: 2026-12-12
---

# 001 — Tool tests live in `tools/{tool}/tests/`, and one script finds and runs them all

## Forced by

Each tool test had to be named twice: once in the CI workflow (now `.github/workflows/check.yml`)
and once in `CONTRIBUTING.md`, as `tools/claude/test_update.py` was. A test missing from either
list is never run, with nothing reporting it. A `test_*.py` next to a tool's scripts was also not
part of the tool folder layout in `tools/README.md` or `tools/@new/`.

## Decision

A tool's tests are `tools/{tool}/tests/test_*.py`. `scripts/checks/tests.bash` finds them, runs
them all in one pytest run with each file's inline script dependencies installed, as the 2026-10-30
addendum describes, and fails if any test fails or none are found. It also fails on a `test_*.py`
placed directly in `tools/{tool}/`, where it belongs in `tests/`. CI and `CONTRIBUTING.md` each
call the script once. `tools/@new/tests/.gitkeep` puts the folder in the template.

## Rejected

- **Tests beside the tool's scripts, each listed in CI and `CONTRIBUTING.md` (the previous
  layout).** A test left off either list never runs, and nothing reports the omission.
- **`uv run --with pytest pytest tools/*/tests`.** pytest ignores each file's inline dependency
  header, so `hypothesis`, which `tools/claude/tests/test_update.py` needs, would have to be listed
  by hand in CI. The 2026-10-30 addendum adopts it, and meets that objection by passing each
  file's header to `uv run --with-requirements`.
- **A glob loop written into the CI workflow.** It cannot also run from `CONTRIBUTING.md` as the
  same command, so a local run and CI could drift apart.

## Risk

pytest searches `tools/`, `features/` and `scripts/` at any depth, as the 2026-10-30 addendum
describes, so no test goes unrun because of where it sits. The risk left is a test placed outside
those three folders, which nothing runs.

## Revisit when

A tool or feature needs a test file deeper than `tests/`. (`features/` gaining tests was the first
trigger, and the first 2026-10-20 addendum below acted on it.)

## Also update

- [x] `tools/README.md`, `tools/@new/`, `.claude/skills/add-tool/SKILL.md`, `CLAUDE.md` and
  `docs/invariants/tools.md` describe the `tests/` folder
- [x] `scripts/check.bash` and `.github/workflows/check.yml` call `scripts/checks/tests.bash`

## Addendum (2026-10-20) — features

The first feature test, `features/update/tests/test_preflight.py`, arrived the same day, so the
convention now covers `features/{feature}/tests/test_*.py` too. `scripts/checks/tests.bash`
searches both `tools/` and `features/`, and fails on a `test_*.py` placed directly in either kind
of folder.

## Addendum (2026-10-20) — one tests check

The runner moved to `scripts/checks/tests.bash` when decision 005 grouped every check by category.
It now also searches `scripts/*/tests/`, and it runs the `link.bash` check and the skills' pytest
suite as well, so every test runs from one script. (The 2026-10-30 addendum below folds the skills'
separate run into one pytest run.) `test_symlinks.py` moved to
`features/update/tests/`, beside the feature it tests, and the docs checker's tests moved to
`scripts/checks/tests/test_docs.py`.

## Addendum (2026-10-30) — one pytest run

> Superseded in part by the 2026-12-12 addendum, which says how the tests run now.

`scripts/checks/tests.bash` now runs every test in one pytest run, spread across the machine's
cores by pytest-xdist, instead of one `uv run` per file and a separate pytest run for the skills.
Run one file at a time, the suite took 5 to 8 minutes on a work laptop, and most commits waited on
it. In one run it took 88 s, collecting the same tests from each file.

This is the option rejected above as `uv run --with pytest pytest tools/*/tests`. Its reversal
condition, a shared `pyproject.toml`, is the end state of decision 008, and that migration has
started. Until #204 creates the project, the objection to it, that each file's dependencies would
be listed by hand, is met another way: `tests.bash` passes each test file to
`uv run --with-requirements`, which reads the file's inline script header, and a file with no header
fails the run. The header stays the one place a test file's dependencies are written, so each file
still runs on its own with `uv run <file>`. Every test shares one environment, so the run does not
check that a header is complete: a package one file uses but only another declares passes here and
fails when that file runs alone. A package missing from every header fails the run with an
`ImportError`, and two headers that pin different versions of one package fail when uv resolves
them.

pytest searches `tools/`, `features/` and `scripts/` at any depth, skipping `@archive/` and
`@new/`, so the depth limits in the risk above no longer leave a test unrun. A `test_*.py` placed
directly in a tool or feature folder still fails the check, because it breaks the layout this
record sets.

## Addendum (2026-11-27) — skills

> Superseded in part by the 2026-12-12 addendum, which says how the tests run now.

A skill's tests sit beside its scripts, at any depth under `tools/agents/config/skills/`, such as
`write-pr-description/scripts/test_check_pr_body.py`, with no inline header: `tests.bash` installs
one set of packages for all of them, as `CONTRIBUTING.md` lists. The `tests/` layout, and the check
against a `test_*.py` placed directly in a folder, apply to `tools/{tool}/`, `features/{feature}/`
and `scripts/{folder}/`. The option rejected above, tests beside a tool's scripts, does not cover
skills.

## Addendum (2026-12-12) — tests run from the root project

`scripts/checks/tests.bash` runs pytest from the repo's uv project with `uv run --locked`, and test
files have no inline header. The packages tests import are declared once, in the project's `dev`
group, and pinned in `uv.lock`, so the 2026-10-30 addendum's install of each header with
`--with-requirements`, and the packages `tests.bash` listed for the skills' tests, are gone.
pytest's settings, such as importlib mode and the folders it searches and skips, live in the root
`pytest.toml`, so `uv run pytest`, with or without a path, collects the same tests `tests.bash`
runs. The root `conftest.py` reads those folders from `pytest.toml` and fails any pytest run that
finds a `test_*.py` placed directly in a tool, feature or scripts folder. A test file runs on its
own with `uv run --locked pytest <file>`. `uv run <file>` on a test file runs no tests and exits 0,
because the file has no header and no `__main__` runner. Every test shares the project's
environment, so a package that nothing in the `dev` group installs fails the run with an
`ImportError`, wherever the test sits. A package that another dev dependency happens to install
passes, so the group lists each package a test, or the code it runs, imports.

This addendum replaces three earlier statements: the Decision section's install of "each file's
inline script dependencies", the 2026-10-30 addendum's install of each header and its
`uv run <file>`, and the 2026-11-27 addendum's package list in `tests.bash`.
