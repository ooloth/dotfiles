#!/usr/bin/env bash
# Starts Claude Code with a permission mode (the caller's, else this machine's), told where the
# repos related to the current repo are cloned. On the work laptop it also exports the Vertex AI
# project when private.env sets one, and runs the work logins first unless --unattended is passed.
# A session in a repo that must use Vertex AI (PRIVATE_VERTEX_ONLY_REPOS), or one passed a leading
# --vertex, as cc-vertex does, is held on Vertex AI for its whole life with --settings, so a caller's
# own --settings, which would replace it, stops such a session from starting.
#
# Related repos are named in the system prompt rather than added with --add-dir, because a clone is
# a working checkout that may be on any branch: adding it would load its CLAUDE.md and present its
# files as current, while a hint lets the session check before relying on it. The hints go in
# --append-system-prompt-file, which Claude Code combines with a caller's --append-system-prompt,
# where a second --append-system-prompt would replace the first. A caller's own
# --append-system-prompt-file is read into the same file as the hints, since a second would replace
# the first.
#
# Run with: cc [claude arguments], or ccc to continue the last session. A leading --unattended
# starts in auto mode on every machine, for a session nobody watches as it starts. A
# caller that passes its own --permission-mode before any --, such as a tool whose sessions read
# text other people wrote, keeps that mode, and cc.bash adds none. With --unattended as well,
# cc.bash refuses to start, since the two would override each other.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../tools/bash/utils.bash"

# Repos a session in the named folder should be told about, one name per line, each cloned beside
# the current repo's main checkout. The pairs come from PRIVATE_RELATED_REPOS in private.env, as
# space-separated FOLDER_PREFIX=RELATED_REPO, because the repos' names are private. A prefix matches
# the repo's worktrees and clones beside it too. Only the work laptop has related repos, and there
# an unset key is named on stderr; one set but empty means no pairs.
related_repos() {
  if ! is_work; then
    return 0
  fi
  if [[ -z "${PRIVATE_RELATED_REPOS+set}" ]]; then
    printf '⚠️  PRIVATE_RELATED_REPOS is unset (see private.env.example), so no related repos are named\n' >&2
    return 0
  fi
  local pair pairs=()
  read -r -a pairs <<<"${PRIVATE_RELATED_REPOS}"
  # The guarded expansion keeps an empty list from failing under bash 3.2's set -u
  for pair in ${pairs[@]+"${pairs[@]}"}; do
    if [[ "$1" == "${pair%%=*}"* ]]; then
      printf '%s\n' "${pair#*=}"
    fi
  done
}

# The folder holding the current repo's main checkout, so every worktree of a repo gets the same
# answer, or the current folder's parent outside a git repo
org_folder() {
  local common
  if common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then
    dirname "$(dirname "${common}")"
  else
    dirname "${PWD}"
  fi
}

# The system prompt line about one related repo, given its name and where it should be cloned
# shellcheck disable=SC2016 # The backticks are markdown for the session, not command substitution
related_repo_hint() {
  local name="$1" path="$2"
  if [[ ! -d "${path}" ]]; then
    printf 'Related repo: `%s` is not cloned at `%s`.\n' "${name}" "${path}"
    return 0
  fi
  printf 'Related repo: `%s` at `%s`. It is a working checkout that may be on a feature branch or behind origin. To read origin'\''s current default branch, run `git -C <path> fetch origin` and then `git -C <path> show origin/HEAD:<file>`. Don'\''t change its branch or files; to change that repo, add a worktree beside it.\n' \
    "${name}" "${path}"
}

# The owner/name of the repo the current folder's origin remote points at, as git reads it after
# any insteadOf rewrite (tools/rex/claude-tab.bash reads it the same way), in lowercase, since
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

# Succeeds when the caller's arguments, up to any --, pass their own settings, which would replace
# the --settings this script adds, since Claude Code keeps only the last one
callers_settings() {
  local arg
  for arg in "$@"; do
    case "${arg}" in
      --) return 1 ;;
      --settings | --settings=*) return 0 ;;
    esac
  done
  return 1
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

  local claude_args=() org hints="" name
  # A session nobody watches as it starts, such as one monitor-prs opens to draft replies, reads
  # text other people wrote. It runs in auto mode on every machine, so a classifier checks each
  # action and blocks one that looks driven by that text. The skill's instructions hold its posts
  # and pushes for approval, but auto mode itself approves a push to the session's own repo, so
  # against a session steered by what it read, the classifier is the only guard that runs. Ask
  # rules were tried and dropped: their prompts showed long gh commands cut short, which could not
  # be reviewed.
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
  # project, or a caller's own --settings, which would replace this one.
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
    if callers_settings "$@"; then
      refuse "This session must use Vertex AI because ${vertex_reason}, and the --settings passed to it would replace the setting that keeps it there"
    fi
    # On a personal Mac too, where nothing above exported it
    export ANTHROPIC_VERTEX_PROJECT_ID="${PRIVATE_VERTEX_PROJECT}" CLOUD_ML_REGION=global
  fi
  # A work session someone is watching runs auth first, which opens a browser login for each work
  # tool whose credentials have expired and waits for it, or for another run's logins, so the
  # session doesn't meet an expired login later, such as after a switch to Vertex AI. The session
  # starts whatever auth finds. One nobody watches skips it, since a login waiting with nobody
  # there would stop it starting.
  if is_work && [[ "${unattended}" == false ]]; then
    uv run --offline "${DOTFILES}/features/auth/auth.py" || true
  fi
  if [[ "${vertex}" == true ]]; then
    # Settings given on the command line outrank the user settings file, including after
    # provider_switch.py rewrites it, so the switch can't move this session to the subscription.
    # Written as one argument, so it can't take the caller's arguments as its own.
    claude_args+=('--settings={"env":{"CLAUDE_CODE_USE_VERTEX":"1"}}')
  fi
  org="$(org_folder)"
  while IFS= read -r name; do
    hints+="$(related_repo_hint "${name}" "${org}/${name}")"$'\n'
  done < <(related_repos "$(basename "${PWD}")")
  if [[ -n "${hints}" ]]; then
    # A caller's own --append-system-prompt-file, such as a worker's rules, would replace the
    # hints' file, since Claude Code keeps only the last one, so its text goes in the same file,
    # before the hints. Arguments after a -- are the prompt, and stay as they are.
    local callers_text="" passed=() arg path after_dashes=false
    while [[ $# -gt 0 ]]; do
      arg="$1"
      shift
      path=""
      if [[ "${after_dashes}" == true ]]; then
        passed+=("${arg}")
        continue
      fi
      case "${arg}" in
        --)
          after_dashes=true
          passed+=("${arg}")
          continue
          ;;
        --append-system-prompt-file)
          if [[ $# -gt 0 ]]; then
            path="$1"
            shift
          fi
          ;;
        --append-system-prompt-file=*) path="${arg#*=}" ;;
        *)
          passed+=("${arg}")
          continue
          ;;
      esac
      if [[ -z "${path}" || ! -r "${path}" ]]; then
        refuse "The --append-system-prompt-file passed to this session can't be read (\"${path}\"), so the session would start without it"
      fi
      callers_text+="$(cat "${path}")"$'\n\n'
    done
    # The guarded expansion keeps an empty list from failing under bash 3.2's set -u
    set -- ${passed[@]+"${passed[@]}"}
    hints="${callers_text}${hints}"
    # Read from a pipe on descriptor 3 rather than a file, so no file is left behind once exec
    # replaces this shell; Claude Code reads it once, as it starts. A process substitution written
    # into the array would be closed before exec under bash 5, which `cc` runs on, though not under
    # macOS's bash 3.2.
    exec 3< <(printf '%s' "${hints%$'\n'}")
    claude_args+=(--append-system-prompt-file /dev/fd/3)
  fi

  # The guarded expansion keeps an empty list from failing under bash 3.2's set -u
  exec claude ${mode_args[@]+"${mode_args[@]}"} ${claude_args[@]+"${claude_args[@]}"} "$@"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
