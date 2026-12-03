#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"
source "${DOTFILES}/tools/node/utils.bash"
source "${DOTFILES}/tools/neovim/utils.bash" # source last to avoid env var overrides

tflint_cask="terraform-linters/tap/tflint"

# Every tflint on PATH must be the cask's. While the old tflint formula owns the link, `brew bundle`
# installs the cask without linking it and still exits 0, so nothing else reports the old one running.
check_tflint_on_path() {
  # Resolved like each tflint below, so a symlinked prefix still compares equal. A Mac with no casks
  # has no Caskroom to resolve.
  local caskroom
  caskroom="$(brew --caskroom)"
  caskroom="$(realpath "${caskroom}" 2>/dev/null || echo "${caskroom}")/tflint/"
  local found=false
  local foreign=()
  local formula=false
  local tflint resolved

  while IFS= read -r tflint; do
    found=true
    resolved="$(realpath "${tflint}")"
    if [[ "${resolved}" != "${caskroom}"* ]]; then
      foreign+=("${tflint} → ${resolved}")
      if [[ "${resolved}" == */Cellar/tflint/* ]]; then
        formula=true
      fi
    fi
  done < <(type -aP tflint)

  if [[ "${found}" == false ]]; then
    error "❌ No tflint is on PATH. Fix: brew reinstall --cask ${tflint_cask}"
    return 1
  fi

  if [[ ${#foreign[@]} -gt 0 ]]; then
    error "❌ A tflint on PATH is not the ${tflint_cask} cask's"
    printf "  - %s\n" "${foreign[@]}" >&2
    if [[ "${formula}" == true ]]; then
      printf "Fix: brew uninstall --formula tflint && brew reinstall --cask %s\n" "${tflint_cask}" >&2
    fi
    return 1
  fi
}

# Neovim and the Brewfile's language servers are bundled before this runs, by the homebrew step in
# a full `u` or by `u neovim` (features/update/tests/test_tools.py)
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

# Last, so a failed check still leaves the upkeep above done
debug "🔍 Checking that tflint is the cask's"
check_tflint_on_path

debug "🚀 All ${TOOL_UPPER} dependencies are up-to-date"
