#!/usr/bin/env bash
# Type-checks every file a type checker covers.
#
# Run with: /bin/bash scripts/checks/types.bash
#
# Python: ty, with settings from ty.toml at the root. ty runs with --project rather than
# --config-file, which would resolve the archive exclude against the working directory. ty exits 0
# when it finds no Python files, so this fails first if git lists none. git lists the files ty
# reads, tracked or untracked but not ignored, so .cache/ and other ignored folders don't count.
#
# The repo root is an extra search path, so a test that loads a script by its file path can still
# import the script's types for its annotations, as `tools.github.repo_settings`. It is a flag
# because ty 0.0.85, run as below, did not apply the same path set as `extra-paths` in ty.toml.
# tools/claude, features/auth and features/update/tests are too, because statusline.py imports
# provider_switch.py and saved_logs, auth.py imports login_lock.py and the update tests import update_home.py
# beside them by their bare names, which Python finds there when it runs the script. So is the
# use-rex skill's scripts folder, whose scripts import workers.py beside them, and
# tools/claude/tests, whose tests share scratch_home.py and log_home.py.
#
# ty, and every package it resolves the scripts' imports from, come from the repo's uv project at
# the versions uv.lock pins. ty reads the project's .venv, and --locked fails when uv.lock is out
# of step with pyproject.toml. --exact removes any package the lock does not hold from .venv first,
# so ty cannot resolve an import here from a package CI's fresh .venv lacks.
set -euo pipefail

DOTFILES="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if [[ -z "$(git -C "${DOTFILES}" ls-files --cached --others --exclude-standard -- '*.py' | head -n 1)" ]]; then
  echo "No Python files found, so nothing would be checked." >&2
  exit 1
fi

echo "== ty check"
uv run --quiet --locked --exact --project "${DOTFILES}" ty check --project "${DOTFILES}" \
  --extra-search-path "${DOTFILES}" --extra-search-path "${DOTFILES}/tools/claude" \
  --extra-search-path "${DOTFILES}/tools/claude/tests" \
  --extra-search-path "${DOTFILES}/features/auth" \
  --extra-search-path "${DOTFILES}/features/update/tests" \
  --extra-search-path "${DOTFILES}/tools/agents/config/skills/use-rex/scripts" "${DOTFILES}"
