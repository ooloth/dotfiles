"""Tests for use-rex's worker scripts, which start Claude Code workers in Rex tabs and watch
them.

Run with: /bin/bash scripts/checks/tests.bash \
  tools/agents/config/skills/use-rex/scripts/test_workers.py

The scripts run as subprocesses through their real entry points, with the real Rex launcher. Only
the programs at the boundary are faked: `rex`, which would open real tabs, and `claude`, which
lists the running sessions. The fake `rex` logs every call and prints Rex's events from a fixture
recorded from a real Rex server, with its IDs replaced. HOME is a temporary folder, so no test
reads a real transcript.
"""

import importlib.util
import json
import os
import stat
import subprocess
import sys
import uuid
from pathlib import Path
from types import ModuleType

import pytest
from hypothesis import given
from hypothesis import strategies as st

SCRIPTS = Path(__file__).parent
FIXTURES = SCRIPTS / "fixtures"
ORCHESTRATOR_SESSION = "11111111-2222-4333-8444-555555555555"

FAKE_REX = """#!/usr/bin/env python3
import json, os, sys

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


# The scripts import `workers` from their own folder, so the tests use that same module: a second
# copy would have its own classes, and Working() from one would not equal Working() from the other
sys.path.insert(0, str(SCRIPTS))
import workers  # noqa: E402

watch_workers = load_script("watch_workers")


@pytest.fixture(scope="module")
def stubs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("bin")
    for name, body in (("rex", FAKE_REX), ("claude", FAKE_CLAUDE)):
        path = folder / name
        path.write_text(body)
        path.chmod(0o755)
    folder.chmod(stat.S_IRUSR | stat.S_IXUSR)
    return folder


def write_own_modes(home: Path, *modes: str) -> None:
    """Writes the orchestrator's transcript, with one user entry per permission mode, in order."""
    folder = home / ".claude" / "projects" / "-tmp-lead"
    folder.mkdir(parents=True, exist_ok=True)
    entries = [{"type": "user", "permissionMode": m, "message": {"content": "go"}} for m in modes]
    (folder / f"{ORCHESTRATOR_SESSION}.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in entries)
    )


@pytest.fixture
def env(tmp_path: Path, stubs: Path) -> dict[str, str]:
    home = tmp_path / "home"
    home.mkdir()
    write_own_modes(home, "auto")
    return {
        **os.environ,
        "PATH": f"{stubs}:{os.environ['PATH']}",
        "HOME": str(home),
        "REX_LOG": str(tmp_path / "rex.log"),
        "CLAUDE_CODE_SESSION_ID": ORCHESTRATOR_SESSION,
        "CLAUDE_AGENTS": json.dumps([{"sessionId": ORCHESTRATOR_SESSION, "name": "lead-7"}]),
    }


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


# watch_workers.py


def test_watch_reports_a_workers_life_from_recorded_events_and_ends_when_its_pane_closes(
    tmp_path: Path, env: dict[str, str]
) -> None:
    record(tmp_path, "alpha", "block:00000000-0000-0000-0000-00000000000a")
    env["REX_EVENTS"] = str(FIXTURES / "worker_events.jsonl")
    result = run("watch_workers.py", str(tmp_path), env=env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "alpha unknown-state no status reported yet",
        "alpha working",
        "alpha turn-ended",
        "alpha working",
        "alpha turn-ended",
        "alpha working",
        "alpha turn-ended",
        "alpha exited 0",
        "alpha closed",
    ]


def test_watch_names_what_a_blocked_worker_waits_on(tmp_path: Path, env: dict[str, str]) -> None:
    record(tmp_path, "beta", "block:00000000-0000-0000-0000-00000000000c")
    env["REX_EVENTS"] = str(FIXTURES / "questioning_worker_events.jsonl")
    result = run("watch_workers.py", str(tmp_path), env=env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "beta unknown-state no status reported yet",
        "beta working",
        "beta blocked:question answer: Pick a colour (red · blue)",
        "beta working",
        "beta turn-ended",
        "beta blocked:permission permission prompt",
        "beta closed",
    ]


def test_watch_starts_from_each_workers_current_state(tmp_path: Path, env: dict[str, str]) -> None:
    record(tmp_path, "beta", "block:00000000-0000-0000-0000-00000000000c")
    env["REX_STATUS"] = json.dumps(
        {"records": [{"state": "blocked", "kind": "permission", "msg": "trust this folder"}]}
    )
    env["REX_EVENTS"] = str(FIXTURES / "questioning_worker_events.jsonl")
    result = run("watch_workers.py", str(tmp_path), env=env)
    assert result.stdout.splitlines()[0] == "beta blocked:permission trust this folder"


def test_watch_says_so_when_rexs_event_stream_ends_with_a_worker_still_open(
    tmp_path: Path, env: dict[str, str]
) -> None:
    record(tmp_path, "alpha", "block:00000000-0000-0000-0000-00000000000a")
    events = tmp_path / "events.jsonl"
    events.write_text(
        "".join((FIXTURES / "worker_events.jsonl").read_text().splitlines(keepends=True)[:5])
    )
    env["REX_EVENTS"] = str(events)
    result = run("watch_workers.py", str(tmp_path), env=env)
    assert result.returncode == 1
    assert "event stream ended" in result.stderr


def test_watch_picks_up_a_worker_started_after_it_began(tmp_path: Path) -> None:
    record(tmp_path, "alpha", "block:00000000-0000-0000-0000-00000000000a")
    known = watch_workers.by_pane(tmp_path)
    record(tmp_path, "beta", "block:00000000-0000-0000-0000-00000000000c")
    lines = (FIXTURES / "questioning_worker_events.jsonl").read_text().splitlines()
    seen = list(
        watch_workers.follow(
            lines, known, {}, lambda: watch_workers.by_pane(tmp_path), workers.current_state
        )
    )
    assert [(w.name, workers.describe(c)) for w, c in seen][:2] == [
        ("beta", "working"),
        ("beta", "blocked:question answer: Pick a colour (red · blue)"),
    ]


def test_watch_keeps_following_a_worker_recorded_but_not_yet_heard_from_when_the_others_close(
    tmp_path: Path,
) -> None:
    record(tmp_path, "alpha", "block:00000000-0000-0000-0000-00000000000a")
    known = watch_workers.by_pane(tmp_path)
    last = {block: workers.Working() for block in known}
    record(tmp_path, "beta", "block:00000000-0000-0000-0000-00000000000c")
    alpha_life = (FIXTURES / "worker_events.jsonl").read_text().splitlines()
    beta_life = (FIXTURES / "questioning_worker_events.jsonl").read_text().splitlines()
    seen = [
        (w.name, workers.describe(c))
        for w, c in watch_workers.follow(
            alpha_life + beta_life,
            known,
            last,
            lambda: watch_workers.by_pane(tmp_path),
            lambda worker: workers.TurnEnded(),
        )
    ]
    closed = seen.index(("alpha", "closed"))
    assert seen[closed + 1] == ("beta", "turn-ended")
    assert ("beta", "blocked:question answer: Pick a colour (red · blue)") in seen[closed:]
    assert seen[-1] == ("beta", "closed")


def test_watch_ends_successfully_only_once_every_recorded_worker_has_closed(
    tmp_path: Path, env: dict[str, str]
) -> None:
    record(tmp_path, "alpha", "block:00000000-0000-0000-0000-00000000000a")
    record(tmp_path, "beta", "block:00000000-0000-0000-0000-00000000000c")
    alpha_only = tmp_path / "alpha.jsonl"
    alpha_only.write_text((FIXTURES / "worker_events.jsonl").read_text())
    env["REX_EVENTS"] = str(alpha_only)
    one_closed = run("watch_workers.py", str(tmp_path), env=env)
    assert one_closed.returncode == 1, one_closed.stdout
    assert "event stream ended" in one_closed.stderr

    both = tmp_path / "both.jsonl"
    both.write_text(
        (FIXTURES / "worker_events.jsonl").read_text()
        + (FIXTURES / "questioning_worker_events.jsonl").read_text()
    )
    env["REX_EVENTS"] = str(both)
    both_closed = run("watch_workers.py", str(tmp_path), env=env)
    assert both_closed.returncode == 0, both_closed.stderr
    assert both_closed.stdout.splitlines()[-1] == "beta closed"


@pytest.mark.parametrize(
    ("state", "kind", "msg", "line"),
    [
        ("working", None, "Reading a file", "working"),
        ("idle", None, None, "idle"),
        ("done", None, None, "turn-ended"),
        ("error", None, "rate limited", "error rate limited"),
        ("error", None, None, "error"),
        ("blocked", "question", "answer: Proceed?", "blocked:question answer: Proceed?"),
        ("blocked", None, None, "blocked:unknown"),
    ],
)
def test_each_state_rex_reports_prints_its_own_line(
    state: str, kind: str | None, msg: str | None, line: str
) -> None:
    block = workers.BlockId("block:00000000-0000-0000-0000-00000000000a")
    change = workers.change_for(workers.StatusReported(block, state, kind, msg))
    assert change is not None and workers.describe(change) == line


# What a line of Rex's events means for a worker


def recorded_line(fixture: str, index: int) -> dict:
    return json.loads((FIXTURES / fixture).read_text().splitlines()[index])


def test_a_subagents_status_record_is_not_the_workers() -> None:
    line = recorded_line("questioning_worker_events.jsonl", 1)
    line["payload"]["event"]["payload"]["payload"]["id"] = "b45nmwwjj"
    assert workers.parse_event(json.dumps(line)) == workers.Unrelated()


def test_a_state_this_code_doesnt_know_is_shown_rather_than_dropped() -> None:
    line = recorded_line("questioning_worker_events.jsonl", 0)
    line["payload"]["event"]["payload"]["payload"]["record"]["state"] = "paused"
    change = workers.change_for(workers.parse_event(json.dumps(line)))
    assert change is not None and workers.describe(change) == "unknown-state paused"


@pytest.mark.parametrize("line", ["", "not json", "[]", '{"type":"client_connected","payload":{}}'])
def test_lines_that_are_not_pane_events_are_unrelated(line: str) -> None:
    assert workers.parse_event(line) == workers.Unrelated()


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
        {"type": "session_event", "payload": {"session_id": "session:s", "event": event}}
    )


def unknown(worker: workers.Worker) -> workers.WorkerChange:
    raise AssertionError(f"{worker.name} needed no state from Rex")


@given(st.lists(STATES, max_size=30))
def test_every_change_is_reported_once_and_no_repeat_is(
    states: list[tuple[str, str | None, str | None]],
) -> None:
    block = workers.BlockId("block:00000000-0000-0000-0000-00000000000a")
    worker = workers.Worker(
        workers.WorkerName("alpha"),
        "Example",
        "/Users/alice/Repos/example",
        "/Users/alice/Repos/example/brief.md",
        workers.ClaudeSessionId("s"),
        workers.RexSessionId("session:s"),
        workers.WindowId("w"),
        block,
    )
    lines = [status_line(block, s) for s in states]
    seen = [c for _, c in watch_workers.follow(lines, {block: worker}, {}, dict, unknown)]
    expected = []
    for line in lines:
        event = workers.parse_event(line)
        change = workers.change_for(event)
        if change is not None and (not expected or expected[-1] != change):
            expected.append(change)
    assert seen == expected
    assert all(a != b for a, b in zip(seen, seen[1:], strict=False))


# start_worker.py


def test_start_records_a_worker_with_the_address_and_transcript_chosen_before_it_starts(
    tmp_path: Path, env: dict[str, str]
) -> None:
    brief = tmp_path / "brief-fix.md"
    brief.write_text("Fix the thing.\n")
    result = run(
        "start_worker.py",
        str(tmp_path),
        "fix-7",
        "Issue 7 (alice): fix",
        str(tmp_path),
        str(brief),
        "--session",
        "session:s1",
        env=env,
    )
    assert result.returncode == 0, result.stderr
    started = json.loads(result.stdout)
    assert started["name"] == "fix-7"
    assert started["block"] == "block:b1"
    assert started["rex_session"] == "session:s1"
    assert uuid.UUID(started["claude_session_id"])
    assert json.loads((tmp_path / "workers.json").read_text())["fix-7"] == started

    window_new = next(c for c in rex_calls(env) if c[:2] == ["window", "new"])
    claude_args = window_new[window_new.index("--") + 3 :]
    rules = tmp_path / "system-fix-7.md"
    assert claude_args == [
        "--unattended",
        "--session-id",
        started["claude_session_id"],
        "--name",
        "fix-7",
        "--append-system-prompt-file",
        str(rules),
        f"Read {brief.resolve()} and do what it asks.",
    ]
    assert rules.read_text().startswith("You are a worker for the Claude Code session named lead-7")


def test_start_refuses_a_second_worker_with_the_same_name(
    tmp_path: Path, env: dict[str, str]
) -> None:
    record(tmp_path, "fix-7", "block:b0")
    before = (tmp_path / "workers.json").read_text()
    brief = tmp_path / "brief.md"
    brief.write_text("x\n")
    result = run(
        "start_worker.py",
        str(tmp_path),
        "fix-7",
        "x",
        str(tmp_path),
        str(brief),
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 1
    assert "already recorded" in result.stderr
    assert (tmp_path / "workers.json").read_text() == before
    assert not any(c[:2] == ["window", "new"] for c in rex_calls(env))


def test_start_records_nothing_when_the_launcher_opens_no_pane(
    tmp_path: Path, env: dict[str, str]
) -> None:
    env["REX_NEW_WINDOW"] = '{"window_id":"window:w1","block_ids":[],"revision":2}'
    brief = tmp_path / "brief.md"
    brief.write_text("x\n")
    result = run(
        "start_worker.py",
        str(tmp_path),
        "fix-7",
        "x",
        str(tmp_path),
        str(brief),
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 1
    assert "opened no tab" in result.stderr
    assert not (tmp_path / "workers.json").exists()


def test_start_refuses_when_this_session_has_no_name_to_report_to(
    tmp_path: Path, env: dict[str, str]
) -> None:
    env["CLAUDE_AGENTS"] = json.dumps([{"sessionId": "someone-else", "name": "other"}])
    brief = tmp_path / "brief.md"
    brief.write_text("x\n")
    result = run(
        "start_worker.py",
        str(tmp_path),
        "fix-7",
        "x",
        str(tmp_path),
        str(brief),
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 1
    assert "lists no name for this session" in result.stderr
    assert not any(c[:2] == ["window", "new"] for c in rex_calls(env))


def test_start_refuses_a_brief_that_doesnt_exist(tmp_path: Path, env: dict[str, str]) -> None:
    result = run(
        "start_worker.py",
        str(tmp_path),
        "fix-7",
        "x",
        str(tmp_path),
        str(tmp_path / "none.md"),
        env=env,
    )
    assert result.returncode == 1
    assert "No brief" in result.stderr


# read_worker_report.py and show_workers.py


def write_transcript(env: dict[str, str], session: str, entries: list[dict]) -> Path:
    folder = Path(env["HOME"]) / ".claude" / "projects" / "-tmp-example"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{session}.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in entries))
    return path


def assistant(*content: dict) -> dict:
    return {"type": "assistant", "message": {"content": list(content)}}


def test_report_is_the_last_text_the_worker_showed_skipping_tool_calls(
    tmp_path: Path, env: dict[str, str]
) -> None:
    session = str(uuid.uuid4())
    record(tmp_path, "fix-7", "block:b1", session)
    write_transcript(
        env,
        session,
        [
            assistant({"type": "text", "text": "Starting."}),
            {"type": "user", "message": {"content": "go"}},
            assistant({"type": "text", "text": "STATUS: needs-answer: alpha or beta?"}),
            assistant({"type": "tool_use", "name": "SendMessage", "input": {}}),
        ],
    )
    result = run("read_worker_report.py", str(tmp_path), "fix-7", env=env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "STATUS: needs-answer: alpha or beta?"


def test_report_says_when_the_worker_has_no_transcript_yet(
    tmp_path: Path, env: dict[str, str]
) -> None:
    record(tmp_path, "fix-7", "block:b1")
    result = run("read_worker_report.py", str(tmp_path), "fix-7", env=env)
    assert result.returncode == 1
    assert "no transcript yet" in result.stderr


def test_show_lists_each_workers_state_now(tmp_path: Path, env: dict[str, str]) -> None:
    session = str(uuid.uuid4())
    record(tmp_path, "fix-7", "block:b1", session)
    write_transcript(env, session, [assistant({"type": "text", "text": "hi"})])
    env["REX_STATUS"] = json.dumps({"records": [{"state": "done", "app": "claude-code"}]})
    result = run("show_workers.py", str(tmp_path), env=env)
    assert result.returncode == 0, result.stderr
    shown = json.loads(result.stdout)
    assert (shown["name"], shown["state"]) == ("fix-7", "turn-ended")
    assert isinstance(shown["transcript_age_s"], int)


def test_a_pane_rex_cant_find_counts_as_closed_and_ends_the_watch(
    tmp_path: Path, env: dict[str, str]
) -> None:
    record(tmp_path, "alpha", "block:00000000-0000-0000-0000-00000000000a")
    env["REX_CALL_ERROR"] = (
        'Error: block target "block:00000000-0000-0000-0000-00000000000a" not found|3'
    )
    env["REX_EVENTS"] = str(FIXTURES / "worker_events.jsonl")
    result = run("watch_workers.py", str(tmp_path), env=env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["alpha closed"]


def test_a_rex_that_cant_answer_is_never_read_as_every_worker_closing(
    tmp_path: Path, env: dict[str, str]
) -> None:
    record(tmp_path, "alpha", "block:00000000-0000-0000-0000-00000000000a")
    env["REX_CALL_ERROR"] = (
        "Error: no Rex server is running at /run/rex.sock, and autostart is disabled|4"
    )
    result = run("show_workers.py", str(tmp_path), env=env)
    assert result.returncode == 0, result.stderr
    state = json.loads(result.stdout)["state"]
    assert state.startswith("unknown-state"), state
    assert "no Rex server is running" in state


def test_report_includes_what_the_worker_sent_its_orchestrator(
    tmp_path: Path, env: dict[str, str]
) -> None:
    session = str(uuid.uuid4())
    record(tmp_path, "fix-7", "block:b1", session)
    report = "STATUS: finished: wrote word.txt\n\nIt holds beta."
    write_transcript(
        env,
        session,
        [
            assistant({"type": "text", "text": "Writing the file."}),
            assistant(
                {
                    "type": "tool_use",
                    "name": "SendMessage",
                    "input": {"to": "lead-7", "message": report},
                }
            ),
        ],
    )
    result = run("read_worker_report.py", str(tmp_path), "fix-7", env=env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == report.replace("\\n", "\n")


# start_worker.py --command


RULES_HEADING = "## Report with SendMessage"
WORKER_RULES = SCRIPTS.parent / "references" / "workers.md"


def test_the_worker_rules_start_worker_copies_still_say_how_to_report() -> None:
    assert RULES_HEADING in WORKER_RULES.read_text()


def test_start_with_a_command_makes_it_the_first_prompt_and_puts_the_rules_in_the_system_prompt(
    tmp_path: Path, env: dict[str, str]
) -> None:
    result = run(
        "start_worker.py",
        str(tmp_path),
        "pr-5-merge",
        "PR 5 (alice): merge-and-verify",
        str(tmp_path),
        "--command",
        "/merge-and-verify octo/widgets#5",
        "--session",
        "session:s1",
        env=env,
    )
    assert result.returncode == 0, result.stderr
    started = json.loads(result.stdout)
    assert started["command"] == "/merge-and-verify octo/widgets#5"
    assert started["brief"] is None

    window_new = next(c for c in rex_calls(env) if c[:2] == ["window", "new"])
    claude_args = window_new[window_new.index("--") + 3 :]
    rules = tmp_path / "system-pr-5-merge.md"
    assert claude_args == [
        "--unattended",
        "--session-id",
        started["claude_session_id"],
        "--name",
        "pr-5-merge",
        "--append-system-prompt-file",
        str(rules),
        "/merge-and-verify octo/widgets#5",
    ]
    text = rules.read_text()
    assert text.splitlines()[0].startswith(
        "You are a worker for the Claude Code session named lead-7"
    )
    assert text.endswith(WORKER_RULES.read_text())


def test_start_refuses_a_command_that_is_not_a_slash_command(
    tmp_path: Path, env: dict[str, str]
) -> None:
    result = run(
        "start_worker.py",
        str(tmp_path),
        "w",
        "x",
        str(tmp_path),
        "--command",
        "commit please",
        env=env,
    )
    assert result.returncode == 1
    assert "starts with /" in result.stderr
    assert not (tmp_path / "workers.json").exists()


@pytest.mark.parametrize("both", [True, False])
def test_start_takes_exactly_one_of_a_brief_and_a_command(
    tmp_path: Path, env: dict[str, str], both: bool
) -> None:
    brief = tmp_path / "brief.md"
    brief.write_text("x\n")
    task = [str(brief), "--command", "/commit"] if both else []
    result = run("start_worker.py", str(tmp_path), "w", "x", str(tmp_path), *task, env=env)
    assert result.returncode == 1
    assert "either a brief file or --command" in result.stderr
    assert not any(c[:2] == ["window", "new"] for c in rex_calls(env))


# start_worker.py: the caller's permission mode, and --worktree


def brief_in(tmp_path: Path) -> Path:
    brief = tmp_path / "brief.md"
    brief.write_text("x\n")
    return brief


def test_start_refuses_a_caller_not_in_auto_mode_because_its_messages_to_workers_would_be_held(
    tmp_path: Path, env: dict[str, str]
) -> None:
    write_own_modes(Path(env["HOME"]), "bypassPermissions")
    result = run(
        "start_worker.py",
        str(tmp_path),
        "w",
        "x",
        str(tmp_path),
        str(brief_in(tmp_path)),
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 1
    assert "bypassPermissions" in result.stderr
    assert "--watch-only" in result.stderr
    assert not any(c[:2] == ["window", "new"] for c in rex_calls(env))
    assert not (tmp_path / "workers.json").exists()


def test_start_judges_the_callers_latest_mode(tmp_path: Path, env: dict[str, str]) -> None:
    write_own_modes(Path(env["HOME"]), "bypassPermissions", "auto")
    result = run(
        "start_worker.py",
        str(tmp_path),
        "w",
        "x",
        str(tmp_path),
        str(brief_in(tmp_path)),
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 0, result.stderr


def test_start_watch_only_works_from_any_mode(tmp_path: Path, env: dict[str, str]) -> None:
    write_own_modes(Path(env["HOME"]), "bypassPermissions")
    result = run(
        "start_worker.py",
        str(tmp_path),
        "w",
        "x",
        str(tmp_path),
        str(brief_in(tmp_path)),
        "--watch-only",
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 0, result.stderr


def test_start_refuses_when_it_cannot_tell_the_callers_mode(
    tmp_path: Path, env: dict[str, str]
) -> None:
    transcript = (
        Path(env["HOME"]) / ".claude" / "projects" / "-tmp-lead" / f"{ORCHESTRATOR_SESSION}.jsonl"
    )
    transcript.unlink()
    result = run(
        "start_worker.py",
        str(tmp_path),
        "w",
        "x",
        str(tmp_path),
        str(brief_in(tmp_path)),
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 1
    assert "Can't tell this session's permission mode" in result.stderr


def test_start_passes_a_worktree_to_claude(tmp_path: Path, env: dict[str, str]) -> None:
    result = run(
        "start_worker.py",
        str(tmp_path),
        "w",
        "x",
        str(tmp_path),
        "--command",
        "/commit",
        "--worktree",
        "237-fix-it",
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 0, result.stderr
    window_new = next(c for c in rex_calls(env) if c[:2] == ["window", "new"])
    claude_args = window_new[window_new.index("--") + 3 :]
    assert claude_args[claude_args.index("-w") + 1] == "237-fix-it"
    assert claude_args[-1] == "/commit"
