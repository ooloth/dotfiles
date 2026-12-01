"""Tests for show_workers.py and read_worker_report.py, which say what each worker is doing and
what it last said.

Run with: /bin/bash scripts/checks/tests.bash tools/agents/config/skills/use-rex/scripts/test_show_and_report.py
"""

import json
import sys
import uuid
from pathlib import Path

import pytest
from worker_fakes import (
    SCRIPTS,
    assistant,
    record,
    rex_calls,
    run,
    write_transcript,
)

sys.path.insert(0, str(SCRIPTS))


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


@pytest.mark.parametrize(
    "args", [["show_workers.py"], ["watch_workers.py"], ["read_worker_report.py"]]
)
def test_help_prints_usage_and_asks_rex_nothing(args: list[str], env: dict[str, str]) -> None:
    result = run(*args, "--help", env=env)
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout
    assert rex_calls(env) == []


def worker_record(name: str, block: str, **changes: object) -> dict:
    return {
        "name": name,
        "label": f"Example: {name}",
        "directory": "/Users/alice/Repos/example",
        "brief": f"/Users/alice/brief-{name}.md",
        "command": None,
        "claude_session_id": "00000000-0000-4000-8000-000000000000",
        "rex_session": "session:s",
        "window": "window:w1",
        "block": block,
    } | changes


@pytest.mark.parametrize(
    ("problem", "registry"),
    [
        ("not an object", [worker_record("a", "block:a")]),
        ("both a brief and a command", {"a": worker_record("a", "block:a", command="/commit")}),
        ("neither a brief nor a command", {"a": worker_record("a", "block:a", brief=None)}),
        ("label", {"a": worker_record("a", "block:a", label=7)}),
        (
            "share",
            {"a": worker_record("a", "block:a"), "b": worker_record("b", "block:a")},
        ),
    ],
)
def test_a_workers_json_these_scripts_did_not_write_is_refused_by_name(
    tmp_path: Path, env: dict[str, str], problem: str, registry: object
) -> None:
    (tmp_path / "workers.json").write_text(json.dumps(registry))
    result = run("show_workers.py", str(tmp_path), env=env)
    assert result.returncode == 1, result.stdout
    assert problem in result.stderr
    assert "Traceback" not in result.stderr


def test_a_status_record_that_is_not_an_object_is_an_unknown_state(
    tmp_path: Path, env: dict[str, str]
) -> None:
    record(tmp_path, "fix-7", "block:b1")
    env["REX_STATUS"] = json.dumps({"records": [1, "done"]})
    result = run("show_workers.py", str(tmp_path), env=env)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["state"].startswith("unknown-state")
