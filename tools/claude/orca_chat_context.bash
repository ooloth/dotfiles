#!/usr/bin/env bash
# Tell a session started in Orca where it may change files, as use-orca says, and a session in
# Orca's chat that it is there, so CLAUDE.md's Orca chat rule applies.
set -euo pipefail
[ -n "${ORCA_AGENT_SESSION_ID-}${ORCA_PANE_KEY-}" ] || exit 0
if [ -n "${ORCA_AGENT_SESSION_ID-}" ]; then
  echo "This session runs in Orca's chat (ORCA_AGENT_SESSION_ID is set)."
fi
echo "In Orca, a session changes files only in a worktree that is not its repo's main checkout, as the use-orca skill says."
