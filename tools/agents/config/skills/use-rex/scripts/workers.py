"""What use-rex's worker scripts share: the run's record of its workers, Rex's events, and the
workers' transcripts.

Imported by start_worker.py, watch_workers.py, show_workers.py and read_worker_report.py, which sit
beside it. It is never run on its own.

Each orchestrator keeps its workers in `<run>/workers.json`, where `<run>` is a folder it made
outside `$TMPDIR`, because Rex resumes a worker with the rules file start_worker.py writes there. A
worker's record holds everything needed to find it again: its Claude session ID, which names its
transcript, its peer name, which `SendMessage` takes, and its Rex pane, whose
events say what state it is in.
"""

import fcntl
import json
import os
import subprocess
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import NewType, assert_never

WorkerName = NewType("WorkerName", str)
ClaudeSessionId = NewType("ClaudeSessionId", str)
RexSessionId = NewType("RexSessionId", str)
WindowId = NewType("WindowId", str)
BlockId = NewType("BlockId", str)

REGISTRY = "workers.json"
REX_TIMEOUT_SECONDS = 15
CLAUDE_TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class Refusal:
    """An expected failure, worded for the person or agent who has to act on it."""

    message: str


@dataclass(frozen=True)
class Brief:
    """A file the worker's first prompt tells it to read and act on."""

    path: str


@dataclass(frozen=True)
class Command:
    """A slash command that is the worker's first prompt, as if the user had typed it."""

    text: str


FirstPrompt = Brief | Command


@dataclass(frozen=True)
class Worker:
    """Every worker gets the worker rules in its system prompt, whichever first prompt it has."""

    name: WorkerName
    label: str
    directory: str
    first: FirstPrompt
    claude_session_id: ClaudeSessionId
    rex_session: RexSessionId
    window: WindowId
    block: BlockId


TEXT_FIELDS = ("name", "label", "directory", "claude_session_id", "rex_session", "window", "block")


def worker_record(worker: Worker) -> dict[str, str | None]:
    """The worker as workers.json holds it, and as start_worker.py prints it."""
    return {
        "name": worker.name,
        "label": worker.label,
        "directory": worker.directory,
        "brief": worker.first.path if isinstance(worker.first, Brief) else None,
        "command": worker.first.text if isinstance(worker.first, Command) else None,
        "claude_session_id": worker.claude_session_id,
        "rex_session": worker.rex_session,
        "window": worker.window,
        "block": worker.block,
    }


def worker_from_record(record: object) -> Worker | Refusal:
    if not isinstance(record, dict):
        return Refusal("its record is not an object")
    for field in TEXT_FIELDS:
        if not isinstance(record.get(field), str):
            return Refusal(f"its {field} is not a string")
    brief, command = record.get("brief"), record.get("command")
    if brief is not None and command is not None:
        return Refusal("it has both a brief and a command")
    if isinstance(brief, str):
        first: FirstPrompt = Brief(brief)
    elif isinstance(command, str):
        first = Command(command)
    else:
        return Refusal("it has neither a brief nor a command")
    return Worker(
        name=WorkerName(record["name"]),
        label=record["label"],
        directory=record["directory"],
        first=first,
        claude_session_id=ClaudeSessionId(record["claude_session_id"]),
        rex_session=RexSessionId(record["rex_session"]),
        window=WindowId(record["window"]),
        block=BlockId(record["block"]),
    )


# The run's record of its workers


def registry_path(run: Path) -> Path:
    return run / REGISTRY


def load_workers(run: Path) -> dict[WorkerName, Worker] | Refusal:
    if not run.is_dir():
        return Refusal(
            f"No run folder at {run}; start_worker.py records workers in a run folder its caller makes"
        )
    path = registry_path(run)
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as error:
        return Refusal(f"{path} is not JSON ({error}); fix or remove it")
    if not isinstance(raw, dict):
        return Refusal(f"{path} is not an object of workers by name; fix or remove it")
    workers: dict[WorkerName, Worker] = {}
    for name, record in raw.items():
        worker = worker_from_record(record)
        if isinstance(worker, Refusal):
            return Refusal(
                f"In {path}, {name} is not a record these scripts wrote: {worker.message}"
            )
        workers[WorkerName(name)] = worker
    panes = [worker.block for worker in workers.values()]
    if len(panes) != len(set(panes)):
        return Refusal(f"In {path}, two workers share a pane; fix or remove it")
    return workers


@contextmanager
def registry_lock(run: Path) -> Generator[None]:
    """Held from reading workers.json to writing it, so two starts into one run folder take turns
    and neither loses the other's worker."""
    with (run / "workers.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def save_workers(run: Path, workers: dict[WorkerName, Worker]) -> None:
    """Writes through a file of its own, so a reader never sees half a record."""
    text = json.dumps({name: worker_record(w) for name, w in workers.items()}, indent=2)
    with tempfile.NamedTemporaryFile(
        "w", dir=run, prefix="workers.", suffix=".partial", delete=False
    ) as partial:
        partial.write(text)
    os.replace(partial.name, registry_path(run))


# Rex's events


@dataclass(frozen=True)
class StatusReported:
    block: BlockId
    state: str
    kind: str | None
    text: str | None


@dataclass(frozen=True)
class ProcessExited:
    block: BlockId
    code: int | None


@dataclass(frozen=True)
class PaneClosed:
    block: BlockId


@dataclass(frozen=True)
class Unrelated:
    pass


RexEvent = StatusReported | ProcessExited | PaneClosed | Unrelated


def as_object(value: object) -> dict:
    """A JSON object as itself, and anything else as an empty one, so reading a level Rex shaped
    differently finds nothing instead of raising."""
    return value if isinstance(value, dict) else {}


def text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) else None


def status_from_record(block: BlockId, record: object) -> StatusReported:
    """One of Claude Code's status records, as Rex reports it in an event or in program_status."""
    fields = as_object(record)
    return StatusReported(
        block,
        str(fields.get("state")),
        text_or_none(fields.get("kind")),
        text_or_none(fields.get("msg")),
    )


def parse_event(line: str) -> RexEvent:
    """Reads one line of `rex events --all --json`. A line in any shape this doesn't expect is
    Unrelated, because the stream also carries clients joining and leaving and other sessions'
    changes."""
    try:
        outer = json.loads(line)
    except json.JSONDecodeError:
        return Unrelated()
    inner = as_object(as_object(as_object(outer).get("payload")).get("event"))
    body = as_object(inner.get("payload"))
    block = body.get("block_id")
    if not isinstance(block, str):
        return Unrelated()
    if inner.get("type") == "block_closed":
        return PaneClosed(BlockId(block))
    if inner.get("type") != "block_event":
        return Unrelated()
    data = as_object(body.get("payload"))
    match body.get("name"):
        case "child_exited":
            code = data.get("exit_code")
            return ProcessExited(BlockId(block), code if isinstance(code, int) else None)
        case "program_status_changed" if not data.get("id"):
            # A record with an id belongs to a subagent the worker started, not the worker itself
            return status_from_record(BlockId(block), data.get("record"))
        case _:
            return Unrelated()


# What changed for a worker


@dataclass(frozen=True)
class NeedsPerson:
    """Waiting at a question, a permission prompt, a held message, a login or the folder-trust
    prompt. The worker can't report this itself, because it is stopped."""

    reason: str
    text: str | None


@dataclass(frozen=True)
class TurnEnded:
    """The worker finished a turn. This never means its work is finished: only its report says
    that."""


@dataclass(frozen=True)
class Working:
    pass


@dataclass(frozen=True)
class Idle:
    """Not working, and no turn just ended, such as a session waiting for its first prompt."""


@dataclass(frozen=True)
class Failed:
    text: str | None


@dataclass(frozen=True)
class Exited:
    code: int | None


@dataclass(frozen=True)
class Gone:
    pass


@dataclass(frozen=True)
class UnknownState:
    """A state this script doesn't know. It is shown rather than dropped, because a watch that
    stays silent looks the same as a worker with nothing to report."""

    raw: str


WorkerChange = NeedsPerson | TurnEnded | Working | Idle | Failed | Exited | Gone | UnknownState


def change_for(event: RexEvent) -> WorkerChange | None:
    match event:
        case StatusReported(state="blocked", kind=kind, text=text):
            return NeedsPerson(kind or "unknown", text)
        case StatusReported(state="done"):
            return TurnEnded()
        case StatusReported(state="working"):
            return Working()
        case StatusReported(state="idle"):
            return Idle()
        case StatusReported(state="error", text=text):
            return Failed(text)
        case StatusReported(state=state):
            return UnknownState(state)
        case ProcessExited(code=code):
            return Exited(code)
        case PaneClosed():
            return Gone()
        case Unrelated():
            return None
        case _:
            assert_never(event)


def describe(change: WorkerChange) -> str:
    match change:
        case NeedsPerson(reason=reason, text=text):
            return f"blocked:{reason} {text}" if text else f"blocked:{reason}"
        case TurnEnded():
            return "turn-ended"
        case Working():
            return "working"
        case Idle():
            return "idle"
        case Failed(text=text):
            return f"error {text}" if text else "error"
        case Exited(code=code):
            return f"exited {code}"
        case Gone():
            return "closed"
        case UnknownState(raw=raw):
            return f"unknown-state {raw}"
        case _:
            assert_never(change)


def current_state(worker: Worker) -> WorkerChange:
    """Asks Rex what state the worker's pane reports right now."""
    try:
        out = subprocess.run(
            [
                "rex",
                "block",
                "call",
                "-s",
                worker.rex_session,
                "-b",
                worker.block,
                "program_status",
            ],
            capture_output=True,
            text=True,
            timeout=REX_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return UnknownState(f"rex did not answer within {REX_TIMEOUT_SECONDS} s")
    if out.returncode != 0:
        # Rex can't find a pane once it has closed. Any other failure, such as a server that isn't
        # running, says nothing about the worker, and reading it as closed would end the watch
        if "not found" in out.stderr:
            return Gone()
        return UnknownState(f"rex failed: {out.stderr.strip()[:120]}")
    try:
        records = as_object(json.loads(out.stdout)).get("records")
    except json.JSONDecodeError:
        return UnknownState(f"rex answered {out.stdout.strip()[:80]!r}")
    if not isinstance(records, list):
        return UnknownState(f"rex answered {out.stdout.strip()[:80]!r}")
    if any(not isinstance(r, dict) for r in records):
        return UnknownState(
            f"rex answered a status that isn't a record: {out.stdout.strip()[:80]!r}"
        )
    own = [r for r in records if not r.get("id")]
    if not own:
        return UnknownState("no status reported yet")
    change = change_for(status_from_record(worker.block, own[0]))
    assert change is not None, "a status report always describes a change"
    return change


# Transcripts and names


def transcript_path(session: ClaudeSessionId) -> Path | None:
    projects = Path.home() / ".claude" / "projects"
    found = sorted(projects.glob(f"*/{session}.jsonl"))
    return found[0] if found else None


def last_assistant_text(transcript: Path) -> str | None:
    """The last thing the worker said: the text of its newest assistant message that holds any, or
    the body of a SendMessage it sent, whichever came later. A worker's report travels in a
    SendMessage, which its tab shows only as a tool call."""
    last = None
    for line in transcript.read_text().splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            # The worker may be writing the last line as this reads it
            continue
        if entry.get("type") != "assistant":
            continue
        content = (entry.get("message") or {}).get("content") or []
        said = []
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text":
                said.append(part.get("text", ""))
            elif part.get("type") == "tool_use" and part.get("name") == "SendMessage":
                said.append((part.get("input") or {}).get("message", ""))
        if any(t.strip() for t in said):
            last = "\n".join(t for t in said if t.strip())
    return last


def own_mode() -> str | Refusal:
    """This session's permission mode, as Claude Code last recorded it in its transcript, on any
    entry that holds `permissionMode`, such as its `permission-mode` entries."""
    me = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not me:
        return Refusal("CLAUDE_CODE_SESSION_ID is not set; run this from a Claude Code session")
    transcript = transcript_path(ClaudeSessionId(me))
    mode = None
    if transcript:
        for line in transcript.read_text().splitlines():
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict) and isinstance(entry.get("permissionMode"), str):
                mode = entry["permissionMode"]
    if mode is None:
        return Refusal(
            f"Can't tell this session's permission mode: no transcript entry records it ({me})"
        )
    return mode


def own_name() -> WorkerName | Refusal:
    """The name other sessions reach this one by with SendMessage."""
    me = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not me:
        return Refusal("CLAUDE_CODE_SESSION_ID is not set; run this from a Claude Code session")
    try:
        out = subprocess.run(
            ["claude", "agents", "--json"],
            capture_output=True,
            text=True,
            timeout=CLAUDE_TIMEOUT_SECONDS,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError) as error:
        return Refusal(f"Could not list Claude sessions with `claude agents --json`: {error}")
    if out.returncode != 0:
        return Refusal(f"`claude agents --json` failed: {out.stderr.strip()}")
    try:
        sessions = json.loads(out.stdout)
    except json.JSONDecodeError:
        return Refusal(
            f"`claude agents --json` printed something that isn't JSON: {out.stdout[:80]!r}"
        )
    for session in sessions:
        if session.get("sessionId") == me and session.get("name"):
            return WorkerName(session["name"])
    return Refusal(f"`claude agents --json` lists no name for this session ({me})")
