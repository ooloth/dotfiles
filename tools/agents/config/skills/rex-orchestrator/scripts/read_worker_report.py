#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Print the last message a worker showed in its tab, read from its transcript.

An orchestrator reads it when a worker's turn ended without a report, or to see a report in full.
A Claude Code tab keeps no scrollback, so its transcript is the only complete copy.

Exit status: 0, or 1 when the worker isn't recorded or has written no transcript yet.

Usage:
  uv run ~/.claude/skills/rex-orchestrator/scripts/read_worker_report.py <run> <name>
"""

import sys
from pathlib import Path

from workers import Refusal, WorkerName, last_assistant_text, load_workers, transcript_path


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    run, name = Path(sys.argv[1]), WorkerName(sys.argv[2])
    workers = load_workers(run)
    if isinstance(workers, Refusal):
        print(workers.message, file=sys.stderr)
        return 1
    worker = workers.get(name)
    if worker is None:
        print(
            f"No worker named {name} in {run}; recorded: {', '.join(workers) or 'none'}",
            file=sys.stderr,
        )
        return 1
    transcript = transcript_path(worker.claude_session_id)
    if transcript is None:
        print(f"{name} has written no transcript yet ({worker.claude_session_id})", file=sys.stderr)
        return 1
    print(last_assistant_text(transcript) or f"{name} has shown no text yet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
