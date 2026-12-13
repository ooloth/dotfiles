"""Fakes and helpers the worker scripts' tests share. The scripts run as subprocesses through
their real entry points, with the real Rex launcher. Only the programs at the boundary are faked:
`rex`, which would open real tabs, and `claude`, which lists the running sessions. The fake `rex`
logs every call and prints Rex's events from a fixture recorded from a real Rex server, with its
pane and session IDs replaced. HOME is a temporary folder, so no test reads a real transcript.
"""

import importlib.util
import json
import subprocess
import sys
import uuid
from pathlib import Path
from types import ModuleType

from hypothesis import strategies as st

SCRIPTS = Path(__file__).parent

FIXTURES = SCRIPTS / "fixtures"

ORCHESTRATOR_SESSION = "11111111-2222-4333-8444-555555555555"

FAKE_REX = """#!/usr/bin/env python3
import json, os, sys, time, uuid

args = sys.argv[1:]
with open(os.environ["REX_LOG"], "a") as log:
    log.write(json.dumps(args) + "\\n")

if args[:2] == ["block", "call"]:
    if os.environ.get("REX_CALL_ERROR"):
        # What rex prints for a pane it can't find (exit 3) or a server it can't reach (exit 4)
        message, code = os.environ["REX_CALL_ERROR"].rsplit("|", 1)
        print(message, file=sys.stderr)
        sys.exit(int(code))
    print(os.environ.get("REX_STATUS", '{"records":[]}'))
elif args[:1] == ["events"]:
    with open(os.environ["REX_EVENTS"]) as events:
        sys.stdout.write(events.read())
elif args[:2] == ["window", "new"]:
    # A slow launch, so two starts at once overlap; and a new pane each time, as Rex gives
    time.sleep(float(os.environ.get("REX_DELAY", "0")))
    if os.environ.get("REX_UNIQUE_PANES"):
        pane = "block:" + str(uuid.uuid4())
        print(json.dumps({"window_id": "window:" + pane, "block_ids": [pane], "revision": 2}))
    else:
        print(os.environ.get("REX_NEW_WINDOW", '{"window_id":"window:w1","block_ids":["block:b1"],"revision":2}'))
else:
    print("unexpected rex call: " + " ".join(args), file=sys.stderr)
    sys.exit(2)
"""

FAKE_CLAUDE = """#!/usr/bin/env python3
import os
print(os.environ["CLAUDE_AGENTS"])
"""


def load_script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_own_modes(home: Path, *modes: str) -> None:
    """Writes the orchestrator's transcript, with one user entry per permission mode, in order."""
    folder = home / ".claude" / "projects" / "-tmp-lead"
    folder.mkdir(parents=True, exist_ok=True)
    entries = [{"type": "user", "permissionMode": m, "message": {"content": "go"}} for m in modes]
    (folder / f"{ORCHESTRATOR_SESSION}.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in entries)
    )


def run(script: str, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


def record(run_dir: Path, name: str, block: str, session: str | None = None) -> None:
    existing = (
        json.loads((run_dir / "workers.json").read_text())
        if (run_dir / "workers.json").exists()
        else {}
    )
    existing[name] = {
        "name": name,
        "label": f"Example: {name}",
        "directory": "/Users/alice/Repos/example",
        "brief": str(run_dir / f"brief-{name}.md"),
        "claude_session_id": session or str(uuid.uuid4()),
        "rex_session": "session:00000000-0000-0000-0000-000000000001",
        "window": "window:w1",
        "block": block,
    }
    (run_dir / "workers.json").write_text(json.dumps(existing))


def rex_calls(env: dict[str, str]) -> list[list[str]]:
    log = Path(env["REX_LOG"])
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def write_transcript(env: dict[str, str], session: str, entries: list[dict]) -> Path:
    folder = Path(env["HOME"]) / ".claude" / "projects" / "-tmp-example"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{session}.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in entries))
    return path


def assistant(*content: dict) -> dict:
    return {"type": "assistant", "message": {"content": list(content)}}


def brief_in(tmp_path: Path) -> Path:
    brief = tmp_path / "brief.md"
    brief.write_text("x\n")
    return brief


def recorded_line(fixture: str, index: int) -> dict:
    return json.loads((FIXTURES / fixture).read_text().splitlines()[index])


STATES = st.sampled_from(
    [
        ("working", None, None),
        ("working", None, "Reading a file"),
        ("idle", None, None),
        ("done", None, None),
        ("blocked", "question", "answer: Proceed?"),
        ("blocked", "permission", "permission prompt"),
        ("error", None, "rate limited"),
    ]
)


def status_line(block: str, state: tuple[str, str | None, str | None]) -> str:
    name, kind, msg = state
    record = (
        {"state": name, "app": "claude-code"}
        | ({"kind": kind} if kind else {})
        | ({"msg": msg} if msg else {})
    )
    event = {
        "type": "block_event",
        "payload": {
            "block_id": block,
            "name": "program_status_changed",
            "payload": {"id": "", "record": record, "reason": "report"},
        },
    }
    return json.dumps(
        {
            "type": "session_event",
            "payload": {"session_id": "session:s", "event": event},
        }
    )
