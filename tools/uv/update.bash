#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"
source "${DOTFILES}/tools/uv/utils.bash"
source "${DOTFILES}/features/update/utils.bash"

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

# Install the Python that .python-version pins, so scripts started with --offline, such as auth and
# secret, find it on every Mac. The project uses only uv's own Python, never Homebrew's.
info "${TOOL_EMOJI} Installing the repo's Python"
uv python install --project "${DOTFILES}"
