#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Print every recorded worker's state now, one JSON line each, for an orchestrator to read before
it replies to the user.

Each line holds the worker's name and tab label, its state in watch_workers.py's words, and how
many seconds ago its transcript last changed, which shows a worker that is busy but quiet.

Exit status: 0, 1 when the run folder or workers.json can't be read, 2 usage error.

Usage:
  uv run ~/.claude/skills/use-rex/scripts/show_workers.py <run>
"""

import argparse
import json
import sys
import time
from pathlib import Path

from workers import Refusal, current_state, describe, load_workers, transcript_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run", help="the folder holding workers.json")
    args = parser.parse_args()
    workers = load_workers(Path(args.run))
    if isinstance(workers, Refusal):
        print(workers.message, file=sys.stderr)
        return 1
    for worker in workers.values():
        transcript = transcript_path(worker.claude_session_id)
        age = round(time.time() - transcript.stat().st_mtime) if transcript else None
        state = describe(current_state(worker))
        print(
            json.dumps(
                {
                    "name": worker.name,
                    "label": worker.label,
                    "state": state,
                    "transcript_age_s": age,
                }
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
