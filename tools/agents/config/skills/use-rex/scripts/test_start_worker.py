"""Tests for start_worker.py, which starts a worker in a Rex tab and records it.

Run with: /bin/bash scripts/checks/tests.bash tools/agents/config/skills/use-rex/scripts/test_start_worker.py
"""

import json
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from worker_fakes import (
    ORCHESTRATOR_SESSION,
    SCRIPTS,
    brief_in,
    record,
    rex_calls,
    run,
    write_own_modes,
)

sys.path.insert(0, str(SCRIPTS))

RULES_HEADING = "## Report with SendMessage"

WORKER_RULES = SCRIPTS.parent / "references" / "workers.md"


def test_the_worker_rules_start_worker_copies_still_say_how_to_report() -> None:
    assert RULES_HEADING in WORKER_RULES.read_text()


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


def test_start_says_the_worker_may_be_running_when_the_launcher_fails_after_opening_a_tab(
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
    assert "may have started" in result.stderr
    assert "in a tab labelled x" in result.stderr
    launched = next(c for c in rex_calls(env) if c[:2] == ["window", "new"])
    session = launched[launched.index("--session-id") + 1]
    assert session in result.stderr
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
    assert result.returncode == 2
    assert "--command" in result.stderr
    assert not any(c[:2] == ["window", "new"] for c in rex_calls(env))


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


def test_a_watch_only_callers_worker_is_told_to_send_it_no_messages(
    tmp_path: Path, env: dict[str, str]
) -> None:
    result = run(
        "start_worker.py",
        str(tmp_path),
        "build",
        "x",
        str(tmp_path),
        "--command",
        "/commit",
        "--watch-only",
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 0, result.stderr
    first_line = (tmp_path / "system-build.md").read_text().splitlines()[0]
    assert first_line == (
        "You are a worker for the Claude Code session named lead-7, which started you to run "
        "your first prompt and only watches: it reads your tab's state and your transcript, and "
        "can't receive your messages. So send it none, and ignore the reporting rules below. End "
        "each turn as your first prompt's own instructions say."
    )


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


def start_in_background(run_dir: Path, name: str, env: dict[str, str]) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [
            sys.executable,
            str(SCRIPTS / "start_worker.py"),
            str(run_dir),
            name,
            f"Example: {name}",
            str(run_dir),
            "--command",
            "/commit",
            "--session",
            "s",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )


def test_starts_into_one_run_folder_at_the_same_time_record_every_worker(
    tmp_path: Path, env: dict[str, str]
) -> None:
    env |= {"REX_DELAY": "1", "REX_UNIQUE_PANES": "1"}
    starts = [start_in_background(tmp_path, name, env) for name in ("alpha", "beta")]
    for start in starts:
        _, err = start.communicate(timeout=60)
        assert start.returncode == 0, err
    assert sorted(json.loads((tmp_path / "workers.json").read_text())) == ["alpha", "beta"]


def test_two_starts_of_one_name_at_the_same_time_open_one_tab_and_refuse_the_other(
    tmp_path: Path, env: dict[str, str]
) -> None:
    env |= {"REX_DELAY": "1", "REX_UNIQUE_PANES": "1"}
    starts = [start_in_background(tmp_path, "alpha", env) for _ in range(2)]
    results = [(s.communicate(timeout=60), s.returncode) for s in starts]
    assert sorted(code for _, code in results) == [0, 1]
    assert any("already recorded" in err for (_, err), _ in results)
    assert len([c for c in rex_calls(env) if c[:2] == ["window", "new"]]) == 1
    assert list(json.loads((tmp_path / "workers.json").read_text())) == ["alpha"]


def test_a_brief_worker_gets_every_worker_rule_in_its_system_prompt(
    tmp_path: Path, env: dict[str, str]
) -> None:
    result = run(
        "start_worker.py",
        str(tmp_path),
        "fix-7",
        "x",
        str(tmp_path),
        str(brief_in(tmp_path)),
        "--session",
        "s",
        env=env,
    )
    assert result.returncode == 0, result.stderr
    text = (tmp_path / "system-fix-7.md").read_text()
    assert text.endswith(WORKER_RULES.read_text())
    for heading in ("## Nobody reads your tab", "## Report with SendMessage"):
        assert heading in text


def test_start_reads_the_callers_mode_from_the_entries_claude_code_records_it_in(
    tmp_path: Path, env: dict[str, str]
) -> None:
    transcript = (
        Path(env["HOME"]) / ".claude" / "projects" / "-tmp-lead" / f"{ORCHESTRATOR_SESSION}.jsonl"
    )
    transcript.write_text(
        json.dumps({"type": "user", "message": {"content": "go"}})
        + "\n"
        + json.dumps(
            {
                "type": "permission-mode",
                "permissionMode": "auto",
                "sessionId": ORCHESTRATOR_SESSION,
            }
        )
        + "\n"
    )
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


def test_every_script_refuses_a_run_folder_that_does_not_exist(env: dict[str, str]) -> None:
    missing = "/Users/alice/no-such-run"
    for args in (
        ["show_workers.py", missing],
        ["watch_workers.py", missing],
        ["read_worker_report.py", missing, "fix-7"],
        ["start_worker.py", missing, "w", "x", "/tmp", "--command", "/commit"],
    ):
        result = run(*args, env=env)
        assert result.returncode == 1, (args, result.stdout, result.stderr)
        assert "No run folder" in result.stderr, args
