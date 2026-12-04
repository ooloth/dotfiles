#!/usr/bin/env bash
# Opens a Rex tab running Claude Code through cc.bash, so the tab's session gets this machine's
# permission mode and the repo's related folders exactly as `cc` would give them. The launcher
# never names a permission mode itself, so cc.bash decides it.
#
# Run with: claude-tab.bash [-s <session>] <tab name> <directory> [claude arguments]
# Unless -s names a session, the tab opens in the session that holds the pane the launcher runs in,
# found through $REX_BLOCK, so a tab opens beside the one that asked for it (decision 017). Rex's
# JSON for the new tab goes to stdout: .block_ids[0] is the pane to capture, and .session_id the
# session to capture it from.
set -euo pipefail

cc="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/claude/cc.bash"

usage() {
  printf 'Usage: %s [-s <session>] <tab name> <directory> [claude arguments]\n' \
    "$(basename "$0")" >&2
  exit 2
}

refuse() {
  printf '%s\n' "$1" >&2
  exit 2
}

# Prints the ID of the session that holds pane $1. `rex whoami` names the session that holds the
# pane in REX_BLOCK now, so this follows the pane if its tab moves; Rex refuses a pane's ID given
# as -s. An answer that names no session, or names another pane, stops the launcher, so a tab never
# opens in a session nobody chose.
pane_session() {
  local located
  # bash 3.2 doesn't carry set -e into the $(pane_session) that calls this, so fail explicitly
  located="$(REX_BLOCK="$1" rex whoami --json)" || return
  printf '%s' "${located}" | jq -er --arg pane "$1" \
    'select(.block_id == $pane) | .session_id | select(type == "string" and length > 0)'
}

main() {
  local session=""
  if [[ "${1:-}" == "-s" ]]; then
    [[ $# -ge 2 && -n "$2" ]] || usage
    session="$2"
    shift 2
  fi
  [[ $# -ge 2 ]] || usage
  local name="$1" dir="$2"
  shift 2

  # Rex sets REX_BLOCK, the pane's id, in every pane it opens. REX_SESSION was reported missing from some panes, so it is not read.
  if [[ -z "${session}" && -z "${REX_BLOCK:-}" ]]; then
    refuse "REX_BLOCK is not set; run from a Rex pane or pass -s <session>"
  fi
  [[ -d "${dir}" ]] || refuse "No such directory: ${dir}"
  [[ -f "${cc}" ]] || refuse "No cc.bash at ${cc}"
  dir="$(cd "${dir}" && pwd)"

  if [[ -z "${session}" ]]; then
    session="$(pane_session "${REX_BLOCK}")" || refuse "Couldn't find the Rex session holding ${REX_BLOCK}"
  fi
  # Rex.app keeps showing its tab when the server's focus moves, and sends key bindings to the
  # server's focused pane. A new tab that took focus would get every key pressed in the tab still on
  # screen, such as cmd+g opening lazygit out of sight, so it leaves focus where it was.
  local opened
  opened="$(rex window new -s "${session}" "${name}" -c "${dir}" --focus=false --json -- bash "${cc}" "$@")"
  # A tab printed without a pane would leave the caller capturing `-b ""`, which is its own pane
  printf '%s' "${opened}" |
    jq -ec --arg session "${session}" \
      'if .window_id and .block_ids[0] then . + {session_id: $session} else error("no pane in: \(.)") end'
}

main "$@"
