---
number: 019
status: accepted
date: 2026-12-12
---

# 019 — The repo's Python is started by file path through the root project

## Forced by

[Decision 008](008-the-repos-python-is-one-uv-project-at-the-repo-root.md) puts all of the repo's
Python in one project, and its 2026-12-12 addendum puts the skill scripts there too, so they share
code through the project's package instead of each carrying an inline header. A script without a
header has to be started through the project, and every caller then needs one way to do it: the
zsh aliases (`auth`, `secret`, `ralph`, `cc-switch`), the hooks and status line in
`tools/claude/config/settings.json`, the skills' instructions and their allow rules, and the bash
runners as #203 ports them. The [question this answers][q] gathered the callers, the options and
the findings, and planned to try the answer on #206's link steps first. Skill scripts are started
far more often than link steps and can be tried now, so they are the first callers instead.

The properties, from the moments a caller starts a script:

- **It works from any directory without changing it**, because an agent starts skill scripts from
  whatever repo it is working in.
- **It starts on this Mac, in CI, in Amp orbs and on a work laptop before gcloud is logged in.**
- **A `uv.lock` out of step with `pyproject.toml` stops the start**, as it stops the checks
  ([decision 018](018-the-uv-project-names-pypi-and-the-checks-start-it-with-locked.md)).
- **Neither the caller's directory nor its `PYTHONPATH` changes which code runs.**
- **A script imports code from its own folder and from the project's package.** use-rex's four
  scripts import `workers.py` beside them, and shared helpers live in the package.
- **Adding a script registers nothing**, as adding a `*.bash` step registers nothing today.
- **Tests and `ty` import the same code the command starts.**
- **A change to a dev-only package never makes a start reach the network.** The status line starts
  a script every few seconds, and `auth` runs before the network is usable.

## Decision

Every caller starts one of the repo's scripts with:

```sh
uv run --locked --no-dev --project <checkout> python -E -s <path to the script>
```

`<checkout>` is `"${DOTFILES}"` where the caller is one of the repo's own files, and
`~/Repos/ooloth/dotfiles`, the install checkout, where it is a skill's instructions or a
`settings.json` command. A skill names its script as `~/.claude/skills/<skill>/scripts/<file>`, so
one allow rule per script still matches the command every skill writes.

The project is packaged so that its root is on `sys.path` through the editable install, and a
script imports shared code by its absolute name (measured 2026-10-29). Python puts a started
script's own folder first on `sys.path`, not the caller's directory, so a script still imports
its neighbours. `-E` ignores `PYTHONPATH` and every other `PYTHON*` variable, and `-s` ignores the
user site folder. Measured on 2026-12-12 from another repo, a `PYTHONPATH` folder holding its own
`argparse.py` replaced the standard library's for a script started without `-E`, and was ignored
with it. `-I` would also drop the script's own folder: use-rex's `show_workers.py` then stopped
with `No module named 'workers'`.

`--no-dev` keeps ruff, ty and pytest out of a start, so a Dependabot bump to one of them never
makes a script install anything. The packages the scripts import are the project's runtime
dependencies. `u` runs `uv sync --locked` on the install checkout, so a start after a lock change
finds its packages installed, offline included.

A check in `scripts/checks/linting.bash` fails on any start of the repo's Python, in a skill, a
`settings.json` command, a `shell.zsh` or a script, written any other way.

Network is the only resource this binds: a start after a lock change that `u` has not synced
installs the new packages first. CPU does not bind. Measured on 2026-12-12 on an M1 with uv
0.13.13, as medians of 20 warm starts from another repo, a script with no dependencies took
56.4 ms this way against 51.7 ms with an inline header, and one importing `pydantic` and
`truststore` 138.8 ms against 134.3 ms. Memory and storage do not bind: one `.venv` replaces a
cached environment per header.

## Rejected

- **By file path with `python -I`.** It drops `PYTHONPATH` too, and is what the question proposed.
  It is rejected because it also drops the script's own folder from `sys.path`, so use-rex's scripts
  stop (measured 2026-12-12). It reverses if no script imports a neighbour.
- **As a module, `python -I -m <module>`.** Callers and tests would name the code the same way. It
  is rejected because a skill folder such as `use-jira` is not a valid module name, so it cannot
  start a skill script. It reverses if skill folders take names Python can import.
- **A command per entry point, from `[project.scripts]` or one CLI with subcommands.** The commands
  are short, and an allow rule names no path. It is rejected for now because every script then has
  to be registered under a name. A terse CLI shaped as service and action, with names chosen for it,
  is a larger change that #377 tracks, and it reverses this record when it lands.
- **`<checkout>/.venv/bin/python` directly.** It saves about 14 ms a start. It is rejected because
  it never checks `uv.lock`, so a stale lock runs silently, and it fails where the `.venv` has not
  been made.

## Risk

The command is long, and an agent that writes it by hand outside a skill's instructions can get it
wrong. The check covers the repo's files, not an agent's ad hoc commands.

`-E` also drops `PYTHON*` variables a caller might mean to pass, such as `PYTHONUNBUFFERED`. No
caller passes one today.

Skill scripts run the install checkout's code and packages, not a worktree's, as the skill files
themselves already do. A change to a shared helper is tried from a worktree by naming that
worktree as `<checkout>`.

## Revisit when

The terse CLI that #377 tracks lands, a skill has to run where this repo is not installed, or uv
finds a script's project through a symlinked path.

## Also update

- [ ] the project is packaged, and the skill scripts' header dependencies move to the project's
  runtime dependencies
- [ ] every skill, `settings.json` command and allow rule, `shell.zsh` alias and script that starts
  the repo's Python uses this command, and the check above fails on any that doesn't
- [ ] `../invariants/skills.md` describes the allow rules for this command
- [ ] `tools/uv/update.bash` runs `uv sync --locked` on the install checkout
- [ ] `CONTRIBUTING.md` says how to start a script
- [ ] the question this answers is deleted, its findings kept at the link below
- [ ] #203's open decisions name this record

[q]: https://github.com/ooloth/dotfiles/blob/388dfd23/docs/questions/what-command-starts-the-repos-python.md
