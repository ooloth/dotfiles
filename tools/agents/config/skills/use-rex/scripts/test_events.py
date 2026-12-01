"""Tests for how workers.py reads a line of Rex's events and names what changed for a worker.

Run with: /bin/bash scripts/checks/tests.bash tools/agents/config/skills/use-rex/scripts/test_events.py
"""

import json
import sys

import pytest
from hypothesis import given
from hypothesis import strategies as st
from worker_fakes import (
    SCRIPTS,
    recorded_line,
)

sys.path.insert(0, str(SCRIPTS))
import workers  # noqa: E402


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


JSON = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=5),
    lambda inner: (
        st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=5), inner, max_size=3)
    ),
    max_leaves=8,
)


@given(st.integers(min_value=0, max_value=4), JSON)
def test_no_line_rex_prints_makes_reading_it_raise(level: int, value: object) -> None:
    """Replaces one level of a real pane event with any JSON value: the line is read or Unrelated,
    never an error."""
    line = recorded_line("questioning_worker_events.jsonl", 1)
    path = [
        ["payload"],
        ["payload", "event"],
        ["payload", "event", "payload"],
        ["payload", "event", "payload", "payload"],
        ["payload", "event", "payload", "payload", "record"],
    ][level]
    target = line
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    event = workers.parse_event(json.dumps(line))
    workers.change_for(event)
