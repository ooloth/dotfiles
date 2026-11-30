#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

# Orca writes this file when a shortcut changes in its settings, so through the link the change
# lands in the repo
symlink "${DOTFILES}/tools/orca/config/keybindings.json" "${HOME}/.orca"
