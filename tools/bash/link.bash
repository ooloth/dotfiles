#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

symlink "${DOTFILES}/tools/bash/config/.bashrc" "${HOME}"
symlink "${DOTFILES}/tools/bash/config/.bash_profile" "${HOME}"
