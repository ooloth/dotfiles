#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Start a Claude Code worker in a Rex tab that reports back to the session running this script.

The worker opens through the Rex launcher, tools/rex/claude-tab.bash, with --unattended, so it runs
in auto mode like every tab nobody watches. This script chooses its Claude session ID, which names
its transcript, and its peer name, which SendMessage takes, so both are known before it starts.
Given a brief file, the worker's first prompt runs the rex-worker skill with this session's peer
name and the brief. Given --command instead, the command is the worker's first prompt, as if the
user had typed it, which a skill such as merge-and-verify needs, and the rex-worker skill's rules
for reporting go into its system prompt, from <run>/system-<name>.md.

The worker is recorded in <run>/workers.json, which watch_workers.py, show_workers.py and
read_worker_report.py read. Prints the worker's record as one JSON line.

Exit status: 0 started, 1 not started (the reason is printed), 2 usage error.

Usage:
  uv run ~/.claude/skills/rex-orchestrator/scripts/start_worker.py <run> <name> <tab label> \
    <directory> (<brief file> | --command '<slash command>') [--session <rex session>]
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


REX_WORKER = Path(__file__).resolve().parents[2] / "rex-worker" / "SKILL.md"
RULES_HEADING = "## Nobody reads your tab"


def worker_rules(orchestrator: WorkerName) -> str | Refusal:
    """The rex-worker skill's rules for reporting, for a worker that starts on a command."""
    skill = REX_WORKER.read_text() if REX_WORKER.is_file() else ""
    if RULES_HEADING not in skill:
        return Refusal(f"{REX_WORKER} has no '{RULES_HEADING}' section to give the worker")
    rules = skill[skill.index(RULES_HEADING) :]
    lead = (
        f"You are a worker for the Claude Code session named {orchestrator}, which started you to "
        f"run your first prompt. Address every message below to {orchestrator}."
    )
    return f"{lead}\n\n{rules}"


def start(args: argparse.Namespace) -> Worker | Refusal:
    run = Path(args.run)
    if not run.is_dir():
        return Refusal(f"No run folder at {run}; make one with mktemp -d")
    if (args.brief is None) == (args.command is None):
        return Refusal(
            "Give either a brief file or --command '<slash command>', not both or neither"
        )
    brief = Path(args.brief).resolve() if args.brief else None
    if brief and not brief.is_file():
        return Refusal(f"No brief at {brief}; write it before starting the worker")
    if args.command is not None and not args.command.startswith("/"):
        return Refusal(f"--command takes a slash command that starts with /, not {args.command!r}")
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
    if brief:
        command += [f"/rex-worker {orchestrator} {brief}"]
    else:
        rules = worker_rules(orchestrator)
        if isinstance(rules, Refusal):
            return rules
        rules_file = run / f"system-{name}.md"
        rules_file.write_text(rules)
        command += ["--append-system-prompt-file", str(rules_file), args.command]
    launched = subprocess.run(command, capture_output=True, text=True)
    if launched.returncode != 0:
        return Refusal(f"The launcher opened no tab: {launched.stderr.strip()}")
    try:
        tab = json.loads(launched.stdout)
        worker = Worker(
            name=name,
            label=args.label,
            directory=str(Path(args.directory).resolve()),
            brief=str(brief) if brief else None,
            command=args.command,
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
    parser.add_argument("brief", nargs="?", help="a file holding the worker's brief")
    parser.add_argument(
        "--command", help="a slash command for the worker's first prompt, in place of a brief"
    )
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
