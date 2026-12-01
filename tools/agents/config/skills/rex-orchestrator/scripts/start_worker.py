#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Start a Claude Code worker in a Rex tab that reports back to the session running this script.

The worker opens through the Rex launcher, tools/rex/claude-tab.bash, with --unattended, so it runs
in auto mode like every tab nobody watches. This script chooses its Claude session ID, which names
its transcript, and its peer name, which SendMessage takes, so both are known before it starts.
The worker's first prompt runs the rex-worker skill with this session's peer name and the brief.

The worker is recorded in <run>/workers.json, which watch_workers.py, show_workers.py and
read_worker_report.py read. Prints the worker's record as one JSON line.

Exit status: 0 started, 1 not started (the reason is printed), 2 usage error.

Usage:
  uv run ~/.claude/skills/rex-orchestrator/scripts/start_worker.py <run> <name> <tab label> \
    <directory> <brief file> [--session <rex session>]
"""

import argparse
import json
import subprocess
import sys
import uuid
from dataclasses import asdict
from pathlib import Path

from workers import (
    BlockId,
    ClaudeSessionId,
    Refusal,
    RexSessionId,
    WindowId,
    Worker,
    WorkerName,
    load_workers,
    own_name,
    save_workers,
)

LAUNCHER = Path(__file__).resolve().parents[5] / "rex" / "claude-tab.bash"


def start(args: argparse.Namespace) -> Worker | Refusal:
    run, brief = Path(args.run), Path(args.brief).resolve()
    if not run.is_dir():
        return Refusal(f"No run folder at {run}; make one with mktemp -d")
    if not brief.is_file():
        return Refusal(f"No brief at {brief}; write it before starting the worker")
    workers = load_workers(run)
    if isinstance(workers, Refusal):
        return workers
    name = WorkerName(args.name)
    if name in workers:
        return Refusal(f"A worker named {name} is already recorded in {run}; choose another name")
    orchestrator = own_name()
    if isinstance(orchestrator, Refusal):
        return orchestrator

    session = ClaudeSessionId(str(uuid.uuid4()))
    command = ["bash", str(LAUNCHER)]
    if args.session:
        command += ["-s", args.session]
    command += [args.label, args.directory, "--unattended", "--session-id", session, "--name", name]
    command += [f"/rex-worker {orchestrator} {brief}"]
    launched = subprocess.run(command, capture_output=True, text=True)
    if launched.returncode != 0:
        return Refusal(f"The launcher opened no tab: {launched.stderr.strip()}")
    try:
        tab = json.loads(launched.stdout)
        worker = Worker(
            name=name,
            label=args.label,
            directory=str(Path(args.directory).resolve()),
            brief=str(brief),
            claude_session_id=session,
            rex_session=RexSessionId(tab["session_id"]),
            window=WindowId(tab["window_id"]),
            block=BlockId(tab["block_ids"][0]),
        )
    except (json.JSONDecodeError, KeyError, IndexError, TypeError):
        return Refusal(f"The launcher printed no tab and pane: {launched.stdout.strip()[:200]!r}")
    save_workers(run, workers | {name: worker})
    return worker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", help="the folder holding workers.json, made with mktemp -d")
    parser.add_argument("name", help="the worker's peer name, such as pr-123-fix")
    parser.add_argument("label", help="the tab's label")
    parser.add_argument("directory", help="the folder the worker runs in")
    parser.add_argument("brief", help="a file holding the worker's brief")
    parser.add_argument(
        "--session", help="the Rex session for the tab, passed to the launcher's -s"
    )
    result = start(parser.parse_args())
    if isinstance(result, Refusal):
        print(result.message, file=sys.stderr)
        return 1
    print(json.dumps(asdict(result)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
