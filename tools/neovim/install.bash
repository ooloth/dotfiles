#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

CONFIG_REPO="ooloth/config.nvim"
LOCAL_REPO_PATH="${HOME}/Repos/${CONFIG_REPO}"

if [[ ! -d "${LOCAL_REPO_PATH}" ]]; then
  info "🦸 Cloning ${CONFIG_REPO}"
  mkdir -p "${LOCAL_REPO_PATH}"
  git clone "git@github.com:${CONFIG_REPO}.git" "${LOCAL_REPO_PATH}"
fi
