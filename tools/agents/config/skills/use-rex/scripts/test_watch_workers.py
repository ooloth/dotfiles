"""Tests for watch_workers.py, which prints each change in a worker's state.

Run with: /bin/bash scripts/checks/tests.bash tools/agents/config/skills/use-rex/scripts/test_watch_workers.py
"""

import json
from pathlib import Path

import pytest
import workers
from hypothesis import given
from hypothesis import strategies as st
from worker_fakes import (
    FIXTURES,
    STATES,
    load_script,
    record,
    run,
    status_line,
)

watch_workers = load_script("watch_workers")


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
        workers.Brief("/Users/alice/Repos/example/brief.md"),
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


def test_a_workers_json_that_cannot_be_read_mid_watch_keeps_the_workers_already_known(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record(tmp_path, "alpha", "block:00000000-0000-0000-0000-00000000000a")
    known = watch_workers.by_pane(tmp_path)
    (tmp_path / "workers.json").write_text("not json")
    lines = (FIXTURES / "questioning_worker_events.jsonl").read_text().splitlines()
    lines += (FIXTURES / "worker_events.jsonl").read_text().splitlines()
    seen = [
        (w.name, workers.describe(c))
        for w, c in watch_workers.follow(
            lines, known, {}, lambda: watch_workers.by_pane(tmp_path), unknown
        )
    ]
    assert seen[-1] == ("alpha", "closed")
    assert "not JSON" in capsys.readouterr().err
