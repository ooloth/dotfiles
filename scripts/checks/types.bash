#!/usr/bin/env bash
# Type-checks every file a type checker covers.
#
# Run with: bash scripts/checks/types.bash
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
# provider_switch.py, auth.py imports login_lock.py and the update tests import update_home.py
# beside them by their bare names, which Python finds there when it runs the script. So is the
# use-rex skill's scripts folder, whose scripts import workers.py beside them.
#
# ty runs from a real virtualenv under .cache/ rather than through `uv run --with`, because uv
# links --with packages into its environment from elsewhere and ty does not follow that link: it
# reports pytest and yaml as unresolved imports.
set -euo pipefail

DOTFILES="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "${DOTFILES}/scripts/checks/versions.bash"

if [[ -z "$(git -C "${DOTFILES}" ls-files --cached --others --exclude-standard -- '*.py' | head -n 1)" ]]; then
  echo "No Python files found, so nothing would be checked." >&2
  exit 1
fi

echo "== ty check"
env_dir="${DOTFILES}/.cache/check-types-env"
uv venv --quiet --allow-existing "${env_dir}"
uv pip install --quiet --python "${env_dir}" "ty==${TY_VERSION}" pytest pyyaml hypothesis \
  beartype 'markdown-it-py>=4,<5' 'youtube-transcript-api>=1,<2' 'truststore==0.10.5' 'pydantic==2.14.3' \
  'playwright>=1.65,<2'
"${env_dir}/bin/ty" check --python "${env_dir}" --project "${DOTFILES}" \
  --extra-search-path "${DOTFILES}" --extra-search-path "${DOTFILES}/tools/claude" \
  --extra-search-path "${DOTFILES}/features/auth" \
  --extra-search-path "${DOTFILES}/features/update/tests" \
  --extra-search-path "${DOTFILES}/tools/agents/config/skills/use-rex/scripts" "${DOTFILES}"
