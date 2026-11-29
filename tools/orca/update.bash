#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

info "🐋 Updating Orca's skills"

# ~/.agents/skills links to tools/agents/config/skills in the install, so run from any other
# checkout the install would write into that one instead of this one
if ! is_install_checkout; then
  echo "⏭️ Skipping Orca's skills: they install into ${DOTFILES_INSTALL} only" >&2
  exit 0
fi

# Copies the skills this Orca build ships into ~/.agents/skills, where .gitignore keeps them out
# of the repo. --agent universal writes only that shared folder, which ~/.claude/skills also links
# to. --force replaces a copy that differs from this build, keeping the old one in
# ~/.agents/.orca-skill-backups, where the installer would otherwise skip it. `orca` is on PATH
# because Orca's Homebrew cask links it into Homebrew's bin.
install_failed=false
result="$(orca skills install --skill orca-cli --skill orchestration --agent universal --force --json)" ||
  install_failed=true

if [[ "${install_failed}" == true ]]; then
  jq -r '.summary.skills[] | "\(.name): \(.line)"' <<<"${result}" 2>/dev/null || echo "${result}"
  error "Orca's skill install failed"
  exit 1
fi

jq -r '.summary.skills[] | "\(.name): \(.line)"' <<<"${result}"

# The installer still exits 0 when it leaves a copy alone, such as one in a folder it can't write
# to, so that copy would stay stale with nothing reporting it.
left_alone="$(jq '.summary.leftAloneCount' <<<"${result}")"
if [[ "${left_alone}" != 0 ]]; then
  error "Orca left ${left_alone} skill copies as they were; the lines above say why"
  exit 1
fi
