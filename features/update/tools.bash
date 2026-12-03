#!/usr/bin/env bash
# Intentionally omitting -e: a failing tool update must not block subsequent tools
set -uo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

# Updates one tool: bundles its Brewfile, then runs its update.bash and its link.bash. Most
# update.bash files don't link, and linking twice is harmless for those that do. A full run bundles
# every Brewfile in the homebrew step instead, so no update.bash bundles
# (features/update/tests/test_tools.py). A failed step doesn't stop the later ones, as in a full
# run, but fails the result.
update_one_tool() {
  local tool="$1"
  local folder="${DOTFILES}/tools/${tool}"

  if [[ ! -f "${folder}/Brewfile" && ! -f "${folder}/update.bash" && ! -f "${folder}/link.bash" ]]; then
    error "❌ Nothing to update for ${tool}: tools/${tool} has no Brewfile, update.bash or link.bash"
    return 1
  fi

  bash "${DOTFILES}/features/update/preflight.bash" "${tool}" || return 1

  local status=0
  if [[ -f "${folder}/Brewfile" ]]; then
    info "🍺 Bundling ${tool}'s Brewfile"
    brew bundle --file="${folder}/Brewfile" || status=1
  fi

  if [[ -f "${folder}/update.bash" ]]; then
    bash "${folder}/update.bash" || status=1
  fi

  if [[ -f "${folder}/link.bash" ]]; then
    run_link_step "${folder}/link.bash" || status=1
  fi

  return "${status}"
}

# With no tool named, updates everything, and is not safe to run just to check a change: the
# homebrew step upgrades every package and runs `brew autoremove`, which can uninstall something
# outside Homebrew still uses, such as the Python a uv tool was built on (#355). Check one tool's
# change with `u <tool>`.
main() {
  local tool="${1:-}"
  local file_name="update.bash"
  local failed_scripts=()

  # If a specific tool is provided as an argument, update only that tool
  if [[ ! -z "$tool" ]]; then
    update_one_tool "${tool}"
    return
  fi

  # Stop before changing anything if a prerequisite is missing, so it shows up in seconds
  bash "${DOTFILES}/features/update/preflight.bash" || return 1

  # Otherwise, update all tools with an update.bash script
  priority_files=(
    "${DOTFILES}/features/update/mode.bash"
    "${DOTFILES}/features/update/symlinks.bash"
    "${DOTFILES}/tools/uv/${file_name}"
    "${DOTFILES}/tools/node/${file_name}"
    # Removes npm copies of Claude Code, which block `brew bundle` from linking its cask.
    # Goes back to alphabetical order once every machine has migrated (#177).
    "${DOTFILES}/tools/claude/${file_name}"
    "${DOTFILES}/tools/homebrew/${file_name}"
  )

  # Run priority files first, collecting any failures without stopping
  for file in "${priority_files[@]}"; do
    bash "$file" || failed_scripts+=("$file")
  done

  # Find all update.bash files at the root level of each tool directory (except @new and @archive),
  # sorted by tool name: every path is the same up to tools/<tool>/, so a plain sort sorts by tool
  update_files=$(find "${DOTFILES}/tools" -maxdepth 2 -type d \( -name "@new" -o -name "@archive" \) -prune -o -type f -name "${file_name}" -print | sort)

  # Filter out priority files from the list
  for file in "${priority_files[@]}"; do
    update_files=$(echo "$update_files" | grep -v "^$file$")
  done

  # Execute the remaining update.bash files, collecting any failures without stopping
  for file in $update_files; do
    bash "$file" || failed_scripts+=("$file")
  done

  # Check the result, so a broken symlink, missing tool or unsafe agent shell is reported here
  local check="${DOTFILES}/features/check/dotfiles.bash"
  bash "$check" || failed_scripts+=("$check")

  # Summarise any failures at the end for visibility
  if [[ ${#failed_scripts[@]} -gt 0 ]]; then
    error "❌ Some updates failed"
    for file in "${failed_scripts[@]}"; do
      # Per-tool scripts are all named "update.bash", so the tool's own directory name
      # identifies them. Feature scripts (features/update/*.bash) have distinct names.
      local label
      label="$(basename "$file" .bash)"
      if [[ "$label" == "update" ]]; then
        label="$(basename "$(dirname "$file")")"
      fi
      printf "  - %s\n" "$label" >&2
    done
    printf "\n" >&2
    return 1
  fi
}

main "$@"
