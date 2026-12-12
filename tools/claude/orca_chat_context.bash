#!/usr/bin/env bash
# Tell a session started in Orca's chat where it is, so CLAUDE.md's Orca chat rule applies.
set -euo pipefail
[ -n "${ORCA_AGENT_SESSION_ID-}" ] || exit 0
echo "This session runs in Orca's chat (ORCA_AGENT_SESSION_ID is set)."
