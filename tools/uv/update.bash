#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"
source "${DOTFILES}/tools/uv/utils.bash"
source "${DOTFILES}/features/update/utils.bash"

# Install the newest patch of the Python that .python-version pins, so scripts started with
# --offline, such as auth and secret, find it on every Mac that has run `u`. The project uses only
# uv's own Python, so Homebrew's Python updates never reach it. It runs on exit, so a failed
# `uv self update` still installs it, and either failure fails the update.
install_python() {
  info "${TOOL_EMOJI} Installing the repo's Python"
  uv python install --upgrade --project "${DOTFILES}"
}
install_python_on_exit() {
  local status=$?
  install_python || status=1
  exit "${status}"
}
trap install_python_on_exit EXIT

update_and_symlink \
  "${TOOL_LOWER}" \
  "${TOOL_UPPER}" \
  "${TOOL_COMMAND}" \
  "${TOOL_EMOJI}" \
  "${TOOL_COMMAND} self update" \
  "${TOOL_COMMAND} --version" \
  "parse_version" \
  "${DOTFILES}/tools/${TOOL_LOWER}/install.bash" \
  "${DOTFILES}/tools/${TOOL_LOWER}/link.bash"

