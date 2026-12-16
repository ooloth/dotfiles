#!/usr/bin/env bash
# Starts Claude Code with a permission mode (the caller's, else this machine's). On the work laptop
# it also exports the Vertex AI project when private.env sets one, and runs the work logins first
# unless --unattended is passed.
# A session in a repo that must use Vertex AI (PRIVATE_VERTEX_ONLY_REPOS), or one passed a leading
# --vertex, as cc-vertex does, is held on Vertex AI for its whole life with --settings. A caller's own
# --settings, such as the permission rules hub gives a session it starts on its own, is merged into
# it, since Claude Code keeps only the last --settings, and a caller's settings that cannot be merged
# stop the session from starting.
#
# Run with: cc [claude arguments], or ccc to continue the last session. A leading --unattended
# starts in auto mode on every machine, for a session nobody watches as it starts. A
# caller that passes its own --permission-mode before any --, such as a tool whose sessions read
# text other people wrote, keeps that mode, and cc.bash adds none. With --unattended as well,
# cc.bash refuses to start, since the two would override each other.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

# The owner/name of the repo the current folder's origin remote points at, as git reads it after
# any insteadOf rewrite, in lowercase, since
# GitHub ignores case in them, or nothing outside git or without an origin. A worktree, including
# one of a bare clone such as hub's, shares its repo's config, so it answers as the repo does.
# Takes git@host:owner/name.git, ssh://git@host/owner/name.git and https://host/owner/name forms.
origin_repo() {
  local url owner name
  url="$(git remote get-url origin 2>/dev/null)" || return 0
  url="${url%/}"
  url="${url%.git}"
  url="${url//:/\/}"
  name="${url##*/}"
  owner="${url%/*}"
  owner="${owner##*/}"
  if [[ -n "${owner}" && -n "${name}" && "${url}" == */* ]]; then
    printf '%s/%s\n' "${owner}" "${name}" | tr '[:upper:]' '[:lower:]'
  fi
}

# Stops before anything starts, saying why on stderr and in a notification, since the session may
# have been opened in a tab or window nobody is watching, which closes or sits unread once this exits
refuse() {
  printf '🚨 %s\n' "$1" >&2
  if command -v osascript >/dev/null; then
    osascript \
      -e 'on run argv' \
      -e 'display notification (item 1 of argv) with title "Claude Code did not start"' \
      -e 'end run' \
      -- "$(basename "${PWD}"): $1" >/dev/null 2>&1 || true
  fi
  exit 2
}

# Succeeds when the caller's arguments, up to any --, choose a permission mode
callers_mode() {
  local arg
  for arg in "$@"; do
    case "${arg}" in
      --) return 1 ;;
      --permission-mode | --permission-mode=*) return 0 ;;
    esac
  done
  return 1
}

# The settings that hold a session on Vertex AI, merged into the caller's own: Claude Code keeps only
# the last --settings, so the caller's must travel in the same one. Sets the globals `merged_settings`
# (the JSON to pass) and `others` (the caller's arguments without its --settings, in order). The
# caller's value is JSON when it starts with {, as hub passes it, and otherwise a file Claude Code
# would read. Refuses settings it cannot read or merge, and a second --settings, rather than drop
# either the caller's rules or the hold on Vertex AI.
merge_vertex_settings() {
  local vertex_json='{"env":{"CLAUDE_CODE_USE_VERTEX":"1"}}'
  local callers="" count=0 after_dashes=false arg
  others=()
  while [[ $# -gt 0 ]]; do
    arg="$1"
    shift
    if [[ "${after_dashes}" == true ]]; then
      others+=("${arg}")
      continue
    fi
    case "${arg}" in
      --)
        after_dashes=true
        others+=("${arg}")
        ;;
      --settings)
        if [[ $# -eq 0 ]]; then
          refuse "--settings was passed with no value"
        fi
        count=$((count + 1))
        callers="$1"
        shift
        ;;
      --settings=*)
        count=$((count + 1))
        callers="${arg#--settings=}"
        ;;
      *) others+=("${arg}") ;;
    esac
  done
  if [[ "${count}" -eq 0 ]]; then
    merged_settings="${vertex_json}"
    return 0
  fi
  if [[ "${count}" -gt 1 ]]; then
    refuse "--settings was passed ${count} times, and only one can be merged with the setting that keeps this session on Vertex AI"
  fi
  if [[ "${callers}" != \{* ]]; then
    if [[ ! -r "${callers}" ]]; then
      refuse "The --settings file ${callers} cannot be read, so it cannot be merged with the setting that keeps this session on Vertex AI"
    fi
    callers="$(cat "${callers}")"
  fi
  if ! command -v jq >/dev/null; then
    refuse "jq is needed to merge the --settings passed to this session with the setting that keeps it on Vertex AI"
  fi
  # The caller's keys survive, and the Vertex AI setting wins over any the caller set
  if ! merged_settings="$(printf '%s' "${callers}" | jq -ce ". * ${vertex_json}" 2>/dev/null)"; then
    refuse "The --settings passed to this session is not a JSON object, so it cannot be merged with the setting that keeps it on Vertex AI"
  fi
}

main() {
  local mode="bypassPermissions"
  if is_work; then
    mode="auto"
    # Every work session can then use Vertex AI, so setting CLAUDE_CODE_USE_VERTEX in the settings
    # file moves it there when provider_switch.py sets the switch (see README.md). The project
    # and region do nothing while that switch is "". The project is private, so it comes from
    # private.env rather than the tracked settings file.
    if [[ -n "${PRIVATE_VERTEX_PROJECT:-}" ]]; then
      export ANTHROPIC_VERTEX_PROJECT_ID="${PRIVATE_VERTEX_PROJECT}" CLOUD_ML_REGION=global
    fi
  fi

  local claude_args=()
  # A session nobody watches as it starts, such as the factory's build stage or a worker
  # `start_worker.py` opens, reads text other people wrote. It runs in auto mode on every machine,
  # so a classifier checks each action no permission rule decides, and blocks one that looks driven
  # by that text. An action an allow rule in the user's settings.json matches, such as `git push` or
  # `gh pr comment`, is approved without the classifier seeing it, and the classifier allows a push
  # to the session's own repo by default (https://code.claude.com/docs/en/permission-modes, read
  # 2026-12-15). So against a session steered by what it read, nothing checks a push or a PR
  # comment that an allow rule matches. Ask rules on those were tried and dropped: their prompts
  # showed long gh commands cut short, which could not be reviewed.
  local unattended=false
  # A leading --vertex, which cc-vertex passes, starts the session on Vertex AI wherever it is
  local vertex=false vertex_reason="--vertex was passed"
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --unattended)
        mode="auto"
        unattended=true
        ;;
      --vertex) vertex=true ;;
      *) break ;;
    esac
    shift
  done
  local mode_args=(--permission-mode "${mode}")
  if callers_mode "$@"; then
    if [[ "${unattended}" == true ]]; then
      refuse "Pass --unattended or --permission-mode, not both: --unattended already chooses auto mode"
    fi
    mode_args=()
  fi
  # A session in a repo PRIVATE_VERTEX_ONLY_REPOS lists runs on Vertex AI for its whole life, because
  # of the data it can reach. The repo is found from the origin remote, so every checkout, worktree
  # and clone of it counts, whatever its folder is called. Each way that could fail without anyone
  # noticing stops the session instead: an unset key, an entry that could never match, no Vertex AI
  # project, or a caller's own --settings that cannot be merged into this one.
  if is_work; then
    if [[ -z "${PRIVATE_VERTEX_ONLY_REPOS+set}" ]]; then
      refuse "PRIVATE_VERTEX_ONLY_REPOS is unset (see private.env.example). Set it to the owner/name repos whose sessions must use Vertex AI, or to \"\" for none. A shell or tmux server started before then keeps its old variables: open a new terminal, or run tmux set-environment -g PRIVATE_VERTEX_ONLY_REPOS with the value"
    fi
    local entries=() entry repo
    read -r -a entries <<<"${PRIVATE_VERTEX_ONLY_REPOS}"
    repo="$(origin_repo)"
    # The guarded expansion keeps an empty list from failing under bash 3.2's set -u
    for entry in ${entries[@]+"${entries[@]}"}; do
      if [[ ! "${entry}" =~ ^[^/]+/[^/]+$ ]]; then
        refuse "PRIVATE_VERTEX_ONLY_REPOS holds \"${entry}\", which is not an owner/name repo, so it could never match"
      fi
      if [[ -n "${repo}" && "$(printf '%s' "${entry}" | tr '[:upper:]' '[:lower:]')" == "${repo}" ]]; then
        vertex=true
        vertex_reason="${repo} is in PRIVATE_VERTEX_ONLY_REPOS"
      fi
    done
  fi
  if [[ "${vertex}" == true ]]; then
    if [[ -z "${PRIVATE_VERTEX_PROJECT:-}" ]]; then
      refuse "PRIVATE_VERTEX_PROJECT is empty (see private.env.example), and this session must use Vertex AI because ${vertex_reason}"
    fi
    local merged_settings others
    merge_vertex_settings "$@"
    # The guarded expansion keeps an empty list from failing under bash 3.2's set -u
    set -- ${others[@]+"${others[@]}"}
    # On a personal Mac too, where nothing above exported it
    export ANTHROPIC_VERTEX_PROJECT_ID="${PRIVATE_VERTEX_PROJECT}" CLOUD_ML_REGION=global
  fi
  # A work session someone is watching runs auth first, which opens a browser login for each work
  # tool whose credentials have expired, sets gcloud's default account when it's unset, and waits
  # for those, or for another run's logins, so the session doesn't meet an expired login later,
  # such as after a switch to Vertex AI. The session starts whatever auth finds. One nobody watches
  # skips it, since a login waiting with nobody there would stop it starting.
  if is_work && [[ "${unattended}" == false ]]; then
    uv run --offline "${DOTFILES}/features/auth/auth.py" || true
  fi
  if [[ "${vertex}" == true ]]; then
    # Settings given on the command line outrank the user settings file, including after
    # provider_switch.py rewrites it, so the switch can't move this session to the subscription.
    # Written as one argument, so it can't take the caller's arguments as its own.
    claude_args+=("--settings=${merged_settings}")
  fi
  # The guarded expansion keeps an empty list from failing under bash 3.2's set -u
  exec claude ${mode_args[@]+"${mode_args[@]}"} ${claude_args[@]+"${claude_args[@]}"} "$@"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
