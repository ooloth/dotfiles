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
#
# Only a Rex pane puts `rex` on PATH, so anywhere else the CLI is found inside Rex's own folder.
# Rex doesn't document that path, so when the folder is there and the CLI isn't, the check fails
# and names the path rather than passing as if Rex weren't installed.
rex_folder="${HOME}/Library/Application Support/com.superlogical.rex"
rex_cli="${rex_folder}/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"
if have rex; then
  rex_cli="rex"
elif [[ ! -x "${rex_cli}" ]]; then
  if [[ -d "${rex_folder}" ]]; then
    error "Rex is installed, but its rex command is neither on PATH nor at ${rex_cli}"
    exit 1
  fi
  echo "⏭️ Rex isn't installed here, so its init.lua and agent skill and hooks aren't checked" >&2
  exit 0
fi

# A mistake in init.lua's change to a built-in resume rule leaves out the whole built-in rule with a
# warning (https://www.superlogical.com/rex/docs/customize/resume-rules, "Debugging"), and
# `rex config check` exits 1 only for an error (its --help), so after the next server restart every
# Claude Code pane would come back as a plain shell with nothing having failed. So any warning or error from loading this checkout's init.lua, and any rule left out, fails
# the update. A report missing either list would otherwise pass with nothing checked.
init_lua="${DOTFILES}/tools/rex/config/init.lua"
config="$("${rex_cli}" config check --json "${init_lua}")" || {
  error "rex config check failed, so ${init_lua} wasn't checked: ${config}"
  exit 1
}
problems="$(jq -r '
  if (.diagnostics | type) != "array" or (.resume_rules_omitted | type) != "array" then
    error("has no list of diagnostics or of resume rules left out")
  else
    (.diagnostics[] | "\(.source): \(.severity): \(.message)"),
    (.resume_rules_omitted[] | "\(.source): the \(.name) resume rule is left out (\(.reason))")
  end' <<<"${config}" 2>&1)" || {
  error "rex config check printed a report this script can't read (${problems}): ${config}"
  exit 1
}
if [[ -n "${problems}" ]]; then
  printf '%s\n' "${problems}" >&2
  error "Rex isn't using every rule in ${init_lua}; fix the lines above (rex config check lists them)"
  exit 1
fi
echo "✅ Every rule in Rex's init.lua is in force"

status="$("${rex_cli}" skill status --json)" || {
  error "rex skill status failed, so the agent skill and hooks Rex installed weren't checked"
  exit 1
}

# An agent Rex did not find on this machine has nothing to keep current. A hook the agent can't
# run is reported as unsupported. Any other state than current, including one this script doesn't
# know, means setup has to run again. A report that lists no agent, or that doesn't say whether Rex
# found one, would otherwise pass with nothing checked, so it fails instead.
stale="$(jq -r '
  if (.harnesses | type) != "array" or (.harnesses | length) == 0 then
    error("lists no agents")
  elif any(.harnesses[]; (.detected | type) != "boolean") then
    error("names an agent without saying whether Rex found it")
  elif all(.harnesses[]; .detected | not) then
    error("found no agent on this machine")
  else
    .harnesses[] | select(.detected) | .id as $agent
    | .items[] | select(.state != "current" and .state != "unsupported")
    | "\($agent) \(.kind) \(.path): \(.state)"
  end' <<<"${status}" 2>&1)" || {
  error "rex skill status printed a report this script can't read (${stale}): ${status}"
  exit 1
}

if [[ -n "${stale}" ]]; then
  printf '%s\n' "${stale}" >&2
  error "Rex's agent skill or hooks are out of date; run 'rex skill setup' and commit what it changes"
  exit 1
fi

checked="$(jq -r '[.harnesses[] | select(.detected) | .id] | join(", ")' <<<"${status}")"
echo "✅ Rex's agent skill and hooks are current for ${checked}"
