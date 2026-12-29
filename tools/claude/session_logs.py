#!/usr/bin/env -S uv run --offline --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Keeps a copy of every Claude Code session's logs, so they can still be read after Claude Code
deletes its own.

Claude Code deletes a session's transcript, its subagents' transcripts and its tool output once the
session has gone unused for cleanupPeriodDays, a setting in config/settings.json. This script copies
every file in ~/.claude/projects to ~/.local/share/claude-sessions, laid out the same way. A log
whose copy has the same size and modified time needs no save, so no separate list says which logs
are saved.

Hooks in settings.json run it with --hook, which starts a save as a process of its own and returns
at once, so no turn waits and a session that exits does not kill the save.

Run with: tools/claude/session_logs.py [--save]. With no argument it prints how the last save went,
and with --save it saves first.
"""

from __future__ import annotations

import sys
from pathlib import Path

from saved_logs.last_save import LogPaths, describe, read_record
from saved_logs.saving import run_save, start_save


def main(argv: list[str], home: Path) -> int:
    paths = LogPaths.under(home)
    match argv:
        case []:
            print(describe(read_record(paths.record)))
            return 0
        case ["--hook"]:
            start_save(home)
            return 0
        case ["--save"]:
            status = run_save(paths)
            print(describe(read_record(paths.record)))
            return status
        case _:
            print("Usage: session_logs.py [--save]", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], Path.home()))
