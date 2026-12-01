#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

info "🦖 Updating rex"

debug "🔗 Symlinking rex configuration"
run_link_step "${DOTFILES}/tools/rex/link.bash"

# `rex skill setup` writes a short skill into each agent, and a session-start hook into those that
# run hooks. Both fetch their text from the rex command each time they run, so a Rex update changes
# what agents are told. The skill and hook files themselves change only when setup runs again, and
# nothing else reports when a newer Rex expects newer ones. Rex is installed from its own download,
# not Homebrew, so a machine without it, such as an Amp orb, skips the check.
if ! have rex; then
  echo "⏭️ Rex isn't installed here, so its agent skill and hooks aren't checked" >&2
  exit 0
fi

status="$(rex skill status --json)" || {
  error "rex skill status failed, so the agent skill and hooks Rex installed weren't checked"
  exit 1
}

# An agent Rex did not find on this machine has nothing to keep current. A hook the agent can't
# run is reported as unsupported. Any other state than current, including one this script doesn't
# know, means setup has to run again.
stale="$(jq -r '
  .harnesses[] | select(.detected) | .id as $agent
  | .items[] | select(.state != "current" and .state != "unsupported")
  | "\($agent) \(.kind) \(.path): \(.state)"' <<<"${status}")" || {
  error "rex skill status printed a report this script can't read: ${status}"
  exit 1
}

if [[ -n "${stale}" ]]; then
  printf '%s\n' "${stale}" >&2
  error "Rex's agent skill or hooks are out of date; run 'rex skill setup' and commit what it changes"
  exit 1
fi
