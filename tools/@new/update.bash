#!/usr/bin/env bash
set -euo pipefail

# TODO: change tool name + update TOOL_* variables in utils.bash
source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"
source "${DOTFILES}/features/update/utils.bash"
source "${DOTFILES}/tools/@new/utils.bash" # source last to avoid env var overrides

# TODO: change update command + version command. A brew tool needs no update.bash: `u` bundles
# its Brewfile, and an update.bash never runs `brew bundle` or `brew upgrade`
# (features/update/tests/test_tools.py).
update_and_symlink \
  "${TOOL_LOWER}" \
  "${TOOL_UPPER}" \
  "${TOOL_COMMAND}" \
  "${TOOL_EMOJI}" \
  "TODO: the command that updates this tool, such as uv tool upgrade ${TOOL_PACKAGE}" \
  "${TOOL_COMMAND} --version" \
  "parse_version" \
  "${DOTFILES}/tools/${TOOL_LOWER}/install.bash" \
  "${DOTFILES}/tools/${TOOL_LOWER}/link.bash"
