#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Start a Claude Code worker in a Rex tab that reports back to the session running this script.

The worker opens through the Rex launcher, tools/rex/claude-tab.bash, with --unattended, so it runs
in auto mode like every tab nobody watches. This script chooses its Claude session ID, which names
its transcript, and its peer name, which SendMessage takes, so both are known before it starts.
Every worker gets the rules in ../references/workers.md in its system prompt, from
<run>/system-<name>.md, under a line naming this session. Its first prompt tells it to read the
brief file, or, given --command instead, is that slash command, as if the user had typed it, which a
skill such as merge-and-verify needs.

A caller whose permission mode isn't auto is refused unless it passes --watch-only, because
messages between sessions in different modes are held, both the caller's to its workers and theirs
back to it. A --watch-only caller reads its workers' results with read_worker_report.py.

The worker is recorded in <run>/workers.json, which watch_workers.py, show_workers.py and
read_worker_report.py read. Starts into one run folder take turns, so none loses another's
worker. Prints the worker's record as one JSON line.

Exit status: 0 started, 1 not started (the reason is printed), 2 usage error.

Usage:
  uv run ~/.claude/skills/use-rex/scripts/start_worker.py <run> <name> <tab label> <directory>
    (<brief file> | --command '<slash command>') [--session <rex session>]
    [--worktree <name>] [--watch-only]
"""

import argparse
import json
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from workers import (
    BlockId,
    Brief,
    ClaudeSessionId,
    Command,
    FirstPrompt,
    Refusal,
    RexSessionId,
    WindowId,
    Worker,
    WorkerName,
    load_workers,
    own_mode,
    own_name,
    registry_lock,
    save_workers,
    worker_record,
)

LAUNCHER = Path(__file__).resolve().parents[5] / "rex" / "claude-tab.bash"
WORKER_RULES = Path(__file__).resolve().parents[1] / "references" / "workers.md"


@dataclass(frozen=True)
class StartRequest:
    run: Path
    name: WorkerName
    label: str
    directory: Path
    first: FirstPrompt
    rex_session: str | None
    worktree: str | None
    watch_only: bool


def worker_rules(orchestrator: WorkerName, watch_only: bool) -> str | Refusal:
    """The rules every worker gets in its system prompt, under a line naming its orchestrator. A
    watch-only orchestrator can't receive messages, so its workers are told to send none."""
    if not WORKER_RULES.is_file():
        return Refusal(f"No worker rules at {WORKER_RULES}")
    if watch_only:
        lead = (
            f"You are a worker for the Claude Code session named {orchestrator}, which started "
            "you to run your first prompt and only watches: it reads your tab's state and your "
            "transcript, and can't receive your messages. So send it none, and ignore the "
            "reporting rules below. End each turn as your first prompt's own instructions say."
        )
    else:
        lead = (
            f"You are a worker for the Claude Code session named {orchestrator}, which started "
            f"you to run your first prompt. Address every message below to {orchestrator}."
        )
    return f"{lead}\n\n{WORKER_RULES.read_text()}"


def first_prompt(first: FirstPrompt) -> str:
    match first:
        case Brief(path=path):
            return f"Read {path} and do what it asks."
        case Command(text=text):
            return text


def launcher_command(
    request: StartRequest, session: ClaudeSessionId, rules_file: Path
) -> list[str]:
    """The launcher's arguments: the tab, then Claude's, with the first prompt last."""
    command = ["bash", str(LAUNCHER)]
    if request.rex_session:
        command += ["-s", request.rex_session]
    command += [
        request.label,
        str(request.directory),
        "--unattended",
        "--session-id",
        session,
        "--name",
        request.name,
    ]
    if request.worktree:
        command += ["-w", request.worktree]
    return command + ["--append-system-prompt-file", str(rules_file), first_prompt(request.first)]


def caller_refusal(request: StartRequest) -> Refusal | WorkerName:
    """Refuses a caller whose messages to and from its workers would be held, and otherwise
    returns the name its workers report to."""
    if not request.watch_only:
        mode = own_mode()
        if isinstance(mode, Refusal):
            return mode
        if mode != "auto":
            return Refusal(
                f"This session runs in {mode} mode and workers run in auto mode, so messages "
                "between it and its workers would be held and may expire. Switch this session to "
                "auto mode, or start one with `cc --permission-mode auto`. A caller that neither "
                "messages its workers nor waits for their messages passes --watch-only."
            )
    return own_name()


def start(request: StartRequest) -> Worker | Refusal:
    if not request.run.is_dir():
        return Refusal(f"No run folder at {request.run}; make it before starting a worker")
    if isinstance(request.first, Brief) and not Path(request.first.path).is_file():
        return Refusal(f"No brief at {request.first.path}; write it before starting the worker")
    if isinstance(request.first, Command) and not request.first.text.startswith("/"):
        return Refusal(
            f"--command takes a slash command that starts with /, not {request.first.text!r}"
        )
    orchestrator = caller_refusal(request)
    if isinstance(orchestrator, Refusal):
        return orchestrator
    rules = worker_rules(orchestrator, request.watch_only)
    if isinstance(rules, Refusal):
        return rules

    # Held through the launch, so a second start of the same name waits and then finds it taken
    # instead of opening a second tab
    with registry_lock(request.run):
        workers = load_workers(request.run)
        if isinstance(workers, Refusal):
            return workers
        if request.name in workers:
            return Refusal(
                f"A worker named {request.name} is already recorded in {request.run}; "
                "choose another name"
            )
        session = ClaudeSessionId(str(uuid.uuid4()))
        rules_file = request.run / f"system-{request.name}.md"
        rules_file.write_text(rules)
        launched = subprocess.run(
            launcher_command(request, session, rules_file), capture_output=True, text=True
        )
        # The launcher can fail after Rex opened the tab, such as when it can't read Rex's reply
        may_be_running = (
            f"The worker may have started in a tab labelled {request.label}, with Claude "
            f"session ID {session}, without being recorded. Check the session's tabs before "
            "starting it again."
        )
        if launched.returncode != 0:
            return Refusal(f"{may_be_running} The launcher said: {launched.stderr.strip()}")
        try:
            tab = json.loads(launched.stdout)
            worker = Worker(
                name=request.name,
                label=request.label,
                directory=str(request.directory.resolve()),
                first=request.first,
                claude_session_id=session,
                rex_session=RexSessionId(tab["session_id"]),
                window=WindowId(tab["window_id"]),
                block=BlockId(tab["block_ids"][0]),
            )
        except (json.JSONDecodeError, KeyError, IndexError, TypeError):
            return Refusal(
                f"{may_be_running} The launcher printed no tab and pane: "
                f"{launched.stdout.strip()[:200]!r}"
            )
        save_workers(request.run, workers | {request.name: worker})
    return worker


def parse_request(argv: list[str]) -> StartRequest:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "run", help="the run folder that holds workers.json, which the caller makes"
    )
    parser.add_argument("name", help="the worker's peer name, such as pr-123-fix")
    parser.add_argument("label", help="the tab's label")
    parser.add_argument("directory", help="the folder the worker runs in")
    first = parser.add_mutually_exclusive_group(required=True)
    first.add_argument("brief", nargs="?", help="a file holding the worker's brief")
    first.add_argument(
        "--command", help="a slash command for the worker's first prompt, in place of a brief"
    )
    parser.add_argument(
        "--session", help="the Rex session for the tab, passed to the launcher's -s"
    )
    parser.add_argument(
        "--worktree",
        help="the name of a worktree for Claude Code to make or reuse under the directory's "
        ".claude/worktrees, passed to claude -w",
    )
    parser.add_argument(
        "--watch-only",
        action="store_true",
        help="start from any permission mode, for a caller that neither messages its workers "
        "nor waits for their messages",
    )
    args = parser.parse_args(argv)
    return StartRequest(
        run=Path(args.run),
        name=WorkerName(args.name),
        label=args.label,
        directory=Path(args.directory),
        first=Brief(str(Path(args.brief).resolve())) if args.brief else Command(args.command),
        rex_session=args.session,
        worktree=args.worktree,
        watch_only=args.watch_only,
    )


def main() -> int:
    result = start(parse_request(sys.argv[1:]))
    if isinstance(result, Refusal):
        print(result.message, file=sys.stderr)
        return 1
    print(json.dumps(worker_record(result)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
