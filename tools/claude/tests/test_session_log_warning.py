"""Tests for tools/claude/saved_logs/warning.py, which decides when the status line warns that
session logs are not being saved.

Run with: uv run --locked pytest tools/claude/tests/test_session_log_warning.py

The rules are pure functions called with fixed times. The checks that read and write files use a
temporary home, with the save they would start replaced by a list of when one was started.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import UTC
from pathlib import Path
from unittest import mock

TOOL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL))  # where the status line finds both modules

from saved_logs import last_save as LOGS  # noqa: E402
from saved_logs import saving as SAVING  # noqa: E402
from saved_logs import warning as WARNING  # noqa: E402

NOW = LOGS.UnixSeconds(1_797_100_000.0)  # 12 December 2026 in UTC
MINUTE = 60.0
DAY = 24 * 3600.0
LIVE = Path("/Users/alice/.claude/projects")
TRANSCRIPT = LIVE / "-Users-alice-app" / "1.jsonl"


def requested(at: float, earlier_unanswered: int):
    return WARNING.Requested(LOGS.UnixSeconds(at), earlier_unanswered)


def stopped(last_completed_at: float):
    return WARNING.SavingStopped(LOGS.UnixSeconds(last_completed_at))


def overdue(count: int, unsaved_since: float):
    return WARNING.LogsOverdue(count, LOGS.UnixSeconds(unsaved_since))


def crash(at: float):
    return LOGS.SaveCrash(LOGS.UnixSeconds(at), "why")


def completed(at: float, *unsaved_since: float, unread: int = 0):
    return LOGS.CompletedSave(
        LOGS.UnixSeconds(at),
        0,
        tuple(
            LOGS.UnsavedLog(
                LOGS.LogName(f"p/{at}"), LOGS.UnixSeconds(at), LOGS.WhyUnsaved.COPY_FAILED, "why"
            )
            for at in unsaved_since
        ),
        tuple(LOGS.UnreadPath(f"p{n}", "why") for n in range(unread)),
    )


def record(at: float, *unsaved_since: float, unread: int = 0):
    return LOGS.SaveRecord(completed(at, *unsaved_since, unread=unread))


def warning_for(save_record, request=None, transcript: Path | None = TRANSCRIPT):
    return WARNING.choose_warning(
        NOW, transcript, LIVE, save_record, request or WARNING.NeverRequested()
    )


class WhenASaveIsRequested(unittest.TestCase):
    def test_only_once_the_last_completed_save_is_five_minutes_old(self) -> None:
        never = WARNING.NeverRequested()
        for age, expected in (
            (0, None),
            (5 * MINUTE - 1, None),
            (5 * MINUTE, requested(NOW, 0)),
        ):
            with self.subTest(age=age):
                self.assertEqual(WARNING.next_request(NOW, record(NOW - age), never), expected)
        self.assertEqual(WARNING.next_request(NOW, LOGS.SaveRecord(), never), requested(NOW, 0))

    def test_a_request_waits_five_minutes_and_counts_the_unanswered_ones_before_it(self) -> None:
        stale = record(NOW - DAY)
        for age, expected in (
            (5 * MINUTE - 1, None),
            (5 * MINUTE, requested(NOW, 2)),
            (15 * MINUTE, requested(NOW, 2)),
            # The Mac slept, so what went unanswered before says nothing about now
            (15 * MINUTE + 1, requested(NOW, 0)),
        ):
            with self.subTest(age=age):
                previous = requested(NOW - age, 1)
                self.assertEqual(WARNING.next_request(NOW, stale, previous), expected)

    def test_a_completed_save_answers_the_request_before_it(self) -> None:
        previous = requested(NOW - 6 * MINUTE, 2)
        answered = record(NOW - 5.5 * MINUTE)
        self.assertEqual(WARNING.next_request(NOW, answered, previous), requested(NOW, 0))

    def test_a_crash_answers_nothing(self) -> None:
        crashed = LOGS.SaveRecord(completed(NOW - DAY), crash(NOW - 1))
        previous = requested(NOW - 5 * MINUTE, 0)
        self.assertEqual(WARNING.next_request(NOW, crashed, previous), requested(NOW, 1))

    def test_a_time_well_ahead_of_the_clock_is_ignored_and_a_slightly_early_one_is_not(
        self,
    ) -> None:
        never = WARNING.NeverRequested()
        self.assertIsNone(WARNING.next_request(NOW, record(NOW + 30), never))
        self.assertIsNotNone(WARNING.next_request(NOW, record(NOW + DAY), never))
        stale = record(NOW - DAY)
        self.assertIsNone(WARNING.next_request(NOW, stale, requested(NOW + 30, 1)))
        self.assertEqual(
            WARNING.next_request(NOW, stale, requested(NOW + DAY, 1)),
            requested(NOW, 0),
        )


class WhenTheLineWarns(unittest.TestCase):
    def test_at_the_third_unanswered_request_and_not_before(self) -> None:
        stale = record(NOW - DAY)
        for earlier, expected in ((0, None), (1, None), (2, stopped(NOW - DAY))):
            with self.subTest(earlier=earlier):
                self.assertEqual(warning_for(stale, requested(NOW, earlier)), expected)

    def test_saves_that_only_crash_show_when_saving_last_worked(self) -> None:
        crashed = LOGS.SaveRecord(completed(NOW - DAY), crash(NOW - 1))
        self.assertEqual(warning_for(crashed, requested(NOW - 2, 2)), stopped(NOW - DAY))
        never = LOGS.SaveRecord(None, crash(NOW - 1))
        self.assertEqual(warning_for(never, requested(NOW - 2, 2)), WARNING.NoSaveOnRecord())

    def test_a_save_that_completes_clears_it(self) -> None:
        self.assertIsNone(warning_for(record(NOW - 1), requested(NOW - 2, 2)))

    def test_a_log_is_overdue_two_days_after_saves_first_fail_on_it(self) -> None:
        self.assertIsNone(warning_for(record(NOW, NOW - 2 * DAY + 1)))
        self.assertEqual(
            warning_for(record(NOW, NOW - 3 * DAY, NOW - 2 * DAY, NOW - DAY)),
            overdue(2, NOW - 3 * DAY),
        )

    def test_a_transcript_outside_the_live_folder_is_not_being_saved(self) -> None:
        self.assertEqual(
            warning_for(record(NOW), transcript=Path("/Users/alice/other/1.jsonl")),
            WARNING.LoggedElsewhere(),
        )

    def test_the_most_serious_warning_shows_when_several_apply(self) -> None:
        elsewhere = Path("/Users/alice/other/1.jsonl")
        everything = record(NOW - DAY, NOW - 3 * DAY, unread=2)
        third = requested(NOW, 2)
        cases = [
            (everything, third, None, WARNING.CheckFailed()),
            (everything, WARNING.RequestNotWritten(), elsewhere, WARNING.CheckFailed()),
            (everything, third, elsewhere, stopped(NOW - DAY)),
            (everything, None, elsewhere, WARNING.LoggedElsewhere()),
            (everything, None, TRANSCRIPT, WARNING.PathsUnread(2)),
            (record(NOW, NOW - 3 * DAY), None, TRANSCRIPT, overdue(1, NOW - 3 * DAY)),
            (record(NOW), None, TRANSCRIPT, None),
        ]
        for save_record, request, transcript, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(warning_for(save_record, request, transcript), expected)

    def test_each_warning_has_its_own_words(self) -> None:
        for warning, text in (
            (WARNING.CheckFailed(), "log check failed"),
            (stopped(NOW), "logs not saved since Dec 12"),
            (WARNING.NoSaveOnRecord(), "no record of logs being saved"),
            (WARNING.LoggedElsewhere(), "logs written outside ~/.claude/projects"),
            (WARNING.PathsUnread(1), "1 log path unreadable"),
            (WARNING.PathsUnread(2), "2 log paths unreadable"),
            (overdue(1, NOW), "1 log unsaved since Dec 12"),
            (overdue(5, NOW), "5 logs unsaved since Dec 12"),
        ):
            with self.subTest(text=text):
                self.assertEqual(WARNING.warning_text(warning, UTC), text)


class CheckingFromEverySession(unittest.TestCase):
    """What the status line does on each refresh, with starting a save replaced by noting when."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.paths = LOGS.LogPaths.under(self.home)
        self.now = NOW
        self.started: list[float] = []
        patch = mock.patch.object(SAVING, "start_save", lambda _home: self.started.append(self.now))
        patch.start()
        self.addCleanup(patch.stop)

    def check(self):
        transcript = self.paths.live / "p" / "1.jsonl"
        return WARNING.check_logs(transcript, self.home, lambda: self.now)

    def test_many_sessions_share_one_request(self) -> None:
        for _session in range(5):
            self.assertIsNone(self.check())
        self.assertEqual(self.started, [NOW])

    def test_a_script_that_never_saves_warns_after_ten_minutes_and_keeps_trying(self) -> None:
        warned_at = None
        for refresh in range(200):
            self.now = NOW + refresh * 5
            if self.check() is not None and warned_at is None:
                warned_at = self.now - NOW
        self.assertEqual(warned_at, 10 * MINUTE)
        self.assertEqual([at - NOW for at in self.started], [0, 300, 600, 900])
        self.assertEqual(self.check(), WARNING.NoSaveOnRecord())

    def test_waking_from_sleep_with_a_request_unanswered_shows_nothing(self) -> None:
        self.check()
        self.now = NOW + 5 * MINUTE
        self.check()
        self.now = NOW + 3 * DAY
        self.assertIsNone(self.check())

    def test_a_request_that_cannot_be_written_warns_at_once_and_starts_nothing(self) -> None:
        (self.home / ".local").write_text("a file where the state folder belongs")
        self.assertEqual(self.check(), WARNING.CheckFailed())
        self.assertEqual(self.started, [])

    def test_a_request_file_that_cannot_be_read_counts_as_none(self) -> None:
        self.check()
        written = [p for p in self.paths.record.parent.iterdir() if p.suffix == ".json"]
        self.assertEqual(len(written), 1)
        self.assertEqual(written[0].stat().st_mode & 0o777, 0o600)
        for text in ("", "[]", '{"latest_requested_at": "now", "earlier_unanswered_count": 2}'):
            with self.subTest(text=text):
                written[0].write_text(text)
                self.assertIsNone(self.check())
                self.assertEqual(json.loads(written[0].read_text())["earlier_unanswered_count"], 0)

    def test_a_live_folder_reached_through_a_link_is_not_elsewhere(self) -> None:
        real = self.home / "moved"
        real.mkdir()
        self.paths.live.parent.mkdir()
        os.symlink(real, self.paths.live)
        for folder in (real, self.paths.live):
            with self.subTest(folder=folder.name):
                transcript = folder / "p" / "1.jsonl"
                self.assertIsNone(WARNING.check_logs(transcript, self.home, lambda: self.now))


if __name__ == "__main__":
    unittest.main()
