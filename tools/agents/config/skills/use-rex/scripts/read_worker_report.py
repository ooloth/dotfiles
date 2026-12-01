#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Print the last thing a worker said, read from its transcript: the text of its newest
assistant message, or the body of a SendMessage it sent, whichever came later.

An orchestrator reads it when a worker's turn ended without a report, or to see a report in full.
A Claude Code tab keeps no scrollback, so its transcript is the only complete copy.

Exit status: 0, 1 when the run folder or workers.json can't be read, or the worker isn't
recorded or has written no transcript yet, 2 usage error.

Usage:
  uv run ~/.claude/skills/use-rex/scripts/read_worker_report.py <run> <name>
"""

import argparse
import sys
from pathlib import Path

from workers import Refusal, WorkerName, last_assistant_text, load_workers, transcript_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run", help="the folder holding workers.json")
    parser.add_argument("name", help="the worker's name")
    args = parser.parse_args()
    run, name = Path(args.run), WorkerName(args.name)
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
