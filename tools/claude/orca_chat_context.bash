#!/usr/bin/env bash
# Tell a session started in Orca's chat where it is, so CLAUDE.md's Orca chat rule applies, and
# where it may change files, as use-orca says.
set -euo pipefail
[ -n "${ORCA_AGENT_SESSION_ID-}" ] || exit 0
echo "This session runs in Orca's chat (ORCA_AGENT_SESSION_ID is set)."
echo "In Orca, a session changes files only in a worktree that is not its repo's main checkout, as the use-orca skill says."
