# Contributing

A new script that is run, rather than sourced, is written in Python
([decision 007](docs/decisions/007-scripts-that-are-run-are-written-in-python.md)) as a
single-file uv script with its dependencies in an inline header. Once the project is packaged,
skill scripts join the root uv project ([decision 008][d008]'s 2026-12-12 addendum) and are started
as [decision 019][d019] says; until then they keep their headers. Two kinds stay in shell, as
decision 007 and its addendum say:

- **Scripts the runners find by file name:** a tool's `install.bash`, which `i <tool>` runs through
  `features/install/tools.bash` (a bare `i` only lists them), and its `update.bash`, `link.bash`
  and `preflight.bash`, which `u` runs. The runners look only for those names, so an `update.py`
  would never run.
- **The first step of setup on a new Mac**, which runs before Python is installed.

## Check a change

```sh
bash scripts/check.bash                       # from the repo root or a worktree
```

The `check` alias runs the same thing from the main checkout, but it picks what to run from the
folder's name, so it finds nothing in a worktree, and an agent's shell has no aliases. Expect it to
pass. It runs five categories, fastest first, and stops at the first that fails. To
run one on its own, run its script under `/bin/bash`, as `check` does, so a newer bash on `PATH`
can't pass what CI's bash 3.2 fails:

```sh
/bin/bash scripts/checks/formatting.bash      # ruff format
uv run scripts/checks/docs.py                 # Markdown prose wraps at 100 columns; see the script
/bin/bash scripts/checks/types.bash           # ty
/bin/bash scripts/checks/linting.bash         # ruff check, shellcheck, zsh utils, skills
/bin/bash scripts/checks/tests.bash           # link.bash check mode alongside one pytest run of every test
/bin/bash scripts/checks/tests.bash <file>... # only these test files, with the same dependencies
```

The tests run across every core with pytest-xdist and print the ten slowest, and `check` prints
how long each category took. pytest ignores a test file's inline script header, so `tests.bash`
installs each header with `uv run --with-requirements`, and a test file in a `tests/` folder with
no header fails the run. Declare a test's dependencies in its header, and add each one to the `dev`
group in `pyproject.toml` too, or ty reports its imports as unresolved. Every test shares one
environment, so a missing declaration shows up only when the file runs on its own with
`uv run <file>`. The tests beside a skill's scripts have no header: they run with the pytest,
hypothesis, pydantic, markdown-it-py, youtube-transcript-api, truststore and playwright that
`tests.bash` installs for every run. A package added to that list also goes in the `dev` group in
`pyproject.toml`, or ty reports its imports as unresolved.

ruff, ty and the packages ty resolves imports from come from the repo's uv project:
`pyproject.toml` names them, `uv.lock` pins every version, and `.python-version` pins Python 3.15.
The project uses only a Python uv installed itself, never Homebrew's. The checks start each tool
with `uv run --locked`, which fails when the lock is out of step with `pyproject.toml`, so after
changing it, run:

```sh
uv lock                                       # update uv.lock to match pyproject.toml
```

Every script's inline header requires Python 3.15 too, and ruff and ty check against 3.15. ruff
calls its 3.15 support unstable and warns once when it runs without a cache, as in CI. Its preview
mode would hide the warning but turns on unreleased rules that can change with each ruff update, so
it stays off. The tests still run outside the project, in one environment holding what every
test's header and `tests.bash` install.

A test that puts a stub or fake tool on `PATH` writes it once per test class or module, in a folder
it then makes read-only, and keeps everything each test changes in that test's own temporary
directory. On a work laptop a newly written executable takes about 200 ms more to start the first
time, so a stub written for every Hypothesis example can cost more than the script under test.
`tools/claude/tests/test_cc.py` shows the pattern in `write_stubs`.

CI runs the same five scripts in the same order, one step each, in `.github/workflows/check.yml`.
A category is named for the kind of check, not the language, so a tool for a new language joins
the matching script. Each check fails when it finds nothing to check: pytest exits 5 when it
collects no tests, and each script refuses to run with no files of the kind it checks. A new check
keeps that property, except where its input is legitimately empty on some machine: then it says it
skipped and why, as `testing.md` in the shared standards describes.

On a work laptop, uv installs packages through the work Artifact Registry index set in
`~/.config/uv/uv.toml`, which authenticates with Application Default Credentials. Inside this
checkout the project's settings win: `pyproject.toml` names PyPI as the index, holds back releases
under 7 days old and uses only uv's own Python, and uv applies them to every `uv run` of a file
under the checkout, the tests and every header script included, from any directory (decision 018).
A script started through a symlinked path, such as `~/.claude/skills/...`, gets none of them and
resolves through the work index, so before running a skill script there, log in:

```sh
gcloud auth login --update-adc <you>@recursion.com
```

On the work laptop, `auth` runs this login along with the other work logins, and only for the ones
that have expired (see `features/auth/README.md`).

Without that login, uv fails with `Incomplete credentials` or a 403 from `python.pkg.dev`. The
managed config names that index as the only default, so uv resolves packages only through it unless
a project names another index, and an install from a lock fetches the URLs the lock records. The
maintainer allows the packages this repo's Python project depends on to come from PyPI on a work
laptop, as long as every one of them is a public package.

Shellcheck settings live in `.shellcheckrc`, not in disable comments. Run it only on `*.sh` and
`*.bash` files and on extensionless scripts with a bash shebang, such as
`tools/codefresh/bin/codefresh`, the files `scripts/checks/linting.bash` checks.

Then run what you changed. Tests passing is not evidence that it works:

- **A `link.bash`:** from the main checkout, run `bash features/update/symlinks.bash <tool>`, then
  `bash features/check/dotfiles.bash`, and read the line for each link. From a worktree, a
  `link.bash` refuses to link, so run it with a temporary `HOME` whose `Repos/ooloth/dotfiles` links
  to the worktree, then list the links under `$h`:

  ```bash
  h="$(mktemp -d)" && mkdir -p "$h/Repos/ooloth" && ln -s "$PWD" "$h/Repos/ooloth/dotfiles"
  HOME="$h" bash tools/<tool>/link.bash
  ```

- **An `update.bash` or a Brewfile:** run `u <tool>` and check its exit status with `echo $?`. It
  runs the tool's preflight, bundles its Brewfile, then runs its `update.bash` and its `link.bash`,
  whichever it has. `u` runs the main checkout's scripts, so from a worktree run
  `bash features/update/tools.bash <tool>`. That runs the real update on this machine. Any link
  step is skipped with a note and the rest of the update runs.
- **The Claude Code status line:** from the checkout you changed, pipe it a payload Claude Code
  sent, with its reset times moved after now, because the line leaves out a window whose reset has
  passed:

  ```bash
  jq --arg d "$PWD" '.workspace.current_dir = $d
    | .rate_limits.five_hour.resets_at = (now + 3 * 3600)
    | .rate_limits.seven_day.resets_at = (now + 4 * 86400)' \
    tools/claude/tests/fixtures/statusline-payload.json \
    | env -u ANTHROPIC_VERTEX_PROJECT_ID COLUMNS=120 tools/claude/statusline.py
  ```

  A session's own status line runs the main checkout's copy, because `settings.json` names it by
  that path, so a change in a worktree shows there only once it reaches the main checkout.
  The command unsets `ANTHROPIC_VERTEX_PROJECT_ID`, which `cc.bash` exports on the work laptop when
  `private.env` sets the project. With it set, each run also applies the Vertex AI switch's saved
  state to the real `~/.claude/settings.json`, a link to the main checkout's tracked
  `tools/claude/config/settings.json` that every session reloads, as each session's status line
  does on every refresh (see `tools/claude/README.md`). It also replaces the usage windows saved in
  the real `~/.local/state/claude/provider.json` with the fixture's, so a fixture edited to 100%
  moves every session to Vertex AI. Unset, the switch does nothing, so the line shows no Vertex AI
  segment. To watch the switch or that segment, leave out `env -u`, set `HOME` to a temporary folder
  holding a copy of `.claude/settings.json`, and edit a fixture window to 100%.
- **A shell function or alias:** open a new shell and call it. An agent's shell does not set up the
  aliases, so there a name such as `cc` finds a program on `PATH` instead. Start a clean
  interactive zsh, keeping the variables Claude Code needs to find its login:
  `env -i HOME="$HOME" USER="$USER" LOGNAME="$LOGNAME" TERM=xterm zsh -ic '<alias> <args>'`.

[d008]: docs/decisions/008-the-repos-python-is-one-uv-project-at-the-repo-root.md
[d019]: docs/decisions/019-the-repos-python-is-started-by-file-path-through-the-root-project.md
