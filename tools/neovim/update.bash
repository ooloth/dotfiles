#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"
source "${DOTFILES}/tools/node/utils.bash"
source "${DOTFILES}/tools/neovim/utils.bash" # source last to avoid env var overrides

# Neovim and the Brewfile's language servers are bundled before this runs, by the homebrew step in
# a full `u` or by `u neovim` (docs/invariants/tools.md)
info "${TOOL_EMOJI} Updating ${TOOL_LOWER}"

# install.bash clones the config.nvim repo the nvim-ide config loads
if ! have "${TOOL_COMMAND}"; then
  bash "${DOTFILES}/tools/${TOOL_LOWER}/install.bash"
fi

debug "🔗 Symlinking ${TOOL_UPPER} configuration"
run_link_step "${DOTFILES}/tools/${TOOL_LOWER}/link.bash"

debug "📦 Updating uv tool dependencies"
for package in "${TOOL_UV_DEPENDENCIES[@]}"; do
  uv tool install --upgrade "${package}"
done

debug "📦 Updating global npm dependencies"
for package in "${TOOL_NPM_DEPENDENCIES[@]}"; do
  ensure_global_npm_package_updated "${package}"
done

debug "📦 Restoring Lazy plugin versions"
NVIM_APPNAME=nvim-ide nvim --headless "+Lazy! restore" +qa >/dev/null 2>&1

debug "🚀 All ${TOOL_UPPER} dependencies are up-to-date"
