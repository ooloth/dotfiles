#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

info "🐋 Updating Orca's skills"

# ~/.agents/skills and ~/.claude/settings.json link into the install, so run from any other
# checkout this would write into that one instead of this one
if ! is_install_checkout; then
  echo "⏭️ Skipping Orca's skills and hooks: they install into ${DOTFILES_INSTALL} only" >&2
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

info "🐋 Turning on Orca's agent status hooks"

# Orca writes its hooks into ~/.claude/settings.json and ~/.codex/hooks.json, with trust entries in
# ~/.codex/config.toml. The first links into this repo, which already holds its entries, so a Mac
# where they are installed shows no change, and an Orca update that changes them shows a diff. The
# two Codex files stay on each Mac.
orca agent hooks on --json >/dev/null
hooks="$(orca agent hooks status --json)"

agents=(claude)
if have codex; then
  agents+=(codex)
fi

missing=()
for agent in "${agents[@]}"; do
  state="$(jq -r --arg agent "${agent}" '.result.statuses[] | select(.agent == $agent) | .state' \
    <<<"${hooks}")"
  echo "${agent}: ${state:-unknown}"
  [[ "${state}" == installed ]] || missing+=("${agent}")
done

if [[ ${#missing[@]} -gt 0 ]]; then
  error "Orca's status hooks are not installed for: ${missing[*]}. Open Orca once, then run 'u orca' again"
  exit 1
fi
