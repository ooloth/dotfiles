"""Tests for tools/claude/saved_logs/warning.py, which decides when the status line warns that
session logs are not being saved.

Run with: uv run --locked pytest tools/claude/tests/test_saved_logs_warning.py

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


def requested(at: float, earlier_unanswered: int):
    return WARNING.Requested(LOGS.UnixSeconds(at), earlier_unanswered)


def stopped(last_completed_at: float):
    return WARNING.SavingStopped(LOGS.UnixSeconds(last_completed_at))


def overdue(count: int, unsaved_since: float):
    return WARNING.LogsOverdue(count, LOGS.UnixSeconds(unsaved_since))


def saved(at: float, *unsaved_since: float, unreadable: int = 0):
    return LOGS.CompletedSave(
        LOGS.UnixSeconds(at),
        0,
        unsaved_logs=tuple(
            LOGS.UnsavedLog(
                LOGS.LogName(f"p/{since}"),
                LOGS.UnixSeconds(since),
                LOGS.WhyUnsaved.COPY_FAILED,
                "why",
            )
            for since in unsaved_since
        ),
        unreadable_paths=tuple(LOGS.UnreadablePath(f"p{n}", "why") for n in range(unreadable)),
        linked_folders=("linked",),
    )


def warnings_for(last, request=None, transcript=WARNING.TranscriptPlace.IN_LIVE_FOLDER):
    return WARNING.choose_warnings(NOW, transcript, last, request or WARNING.NeverRequested())


class WhenASaveIsRequested(unittest.TestCase):
    def test_only_once_the_last_completed_save_is_five_minutes_old(self) -> None:
        never = WARNING.NeverRequested()
        for age, expected in (
            (0, None),
            (5 * MINUTE - 1, None),
            (5 * MINUTE, requested(NOW, 0)),
        ):
            with self.subTest(age=age):
                self.assertEqual(WARNING.next_request(NOW, saved(NOW - age), never), expected)
        self.assertEqual(WARNING.next_request(NOW, LOGS.NoSaveYet(), never), requested(NOW, 0))

    def test_a_request_waits_five_minutes_and_counts_the_unanswered_ones_before_it(self) -> None:
        stale = saved(NOW - 10 * DAY)
        for age, expected in (
            (5 * MINUTE - 1, None),
            (5 * MINUTE, requested(NOW, 2)),
            (15 * MINUTE, requested(NOW, 2)),
            (3 * DAY, requested(NOW, 2)),
        ):
            with self.subTest(age=age):
                previous = requested(NOW - age, 1)
                self.assertEqual(WARNING.next_request(NOW, stale, previous), expected)

    def test_a_completed_save_answers_the_request_before_it(self) -> None:
        previous = requested(NOW - 6 * MINUTE, 2)
        answered = saved(NOW - 5.5 * MINUTE)
        self.assertEqual(WARNING.next_request(NOW, answered, previous), requested(NOW, 0))

    def test_a_time_well_ahead_of_the_clock_is_ignored_and_one_slightly_ahead_is_not(
        self,
    ) -> None:
        never = WARNING.NeverRequested()
        self.assertIsNone(WARNING.next_request(NOW, saved(NOW + 30), never))
        self.assertIsNotNone(WARNING.next_request(NOW, saved(NOW + DAY), never))
        stale = saved(NOW - DAY)
        self.assertIsNone(WARNING.next_request(NOW, stale, requested(NOW + 30, 1)))
        self.assertEqual(
            WARNING.next_request(NOW, stale, requested(NOW + DAY, 1)),
            requested(NOW, 2),
        )


class WhenTheLineWarns(unittest.TestCase):
    def test_at_the_third_unanswered_request_and_not_before(self) -> None:
        for last, warning in (
            (saved(NOW - DAY), stopped(NOW - DAY)),
            (LOGS.NoSaveYet(), WARNING.NoSaveOnRecord()),
            (LOGS.UnreadableRecord("why"), WARNING.NoSaveOnRecord()),
            # Finished while the clock was ahead, so it answers nothing asked since
            (saved(NOW + DAY), WARNING.NoSaveOnRecord()),
        ):
            for earlier, expected in ((0, ()), (1, ()), (2, (warning,))):
                with self.subTest(last=last, earlier=earlier):
                    self.assertEqual(warnings_for(last, requested(NOW, earlier)), expected)

    def test_a_save_that_completes_clears_it(self) -> None:
        self.assertEqual(warnings_for(saved(NOW - 1), requested(NOW - 2, 2)), ())

    def test_a_log_is_overdue_once_it_was_two_days_unsaved_at_the_last_save(self) -> None:
        self.assertEqual(warnings_for(saved(NOW, NOW - 2 * DAY + 1)), ())
        self.assertEqual(
            warnings_for(saved(NOW, NOW - 3 * DAY, NOW - 2 * DAY, NOW - DAY)),
            (overdue(2, NOW - 3 * DAY),),
        )
        # The Mac slept for three days after one failed save
        self.assertEqual(warnings_for(saved(NOW - 3 * DAY, NOW - 3 * DAY)), ())

    def test_every_warning_that_applies_is_given_most_serious_first(self) -> None:
        last = saved(NOW - DAY, NOW - 4 * DAY, unreadable=2)
        elsewhere = WARNING.TranscriptPlace.ELSEWHERE
        self.assertEqual(
            warnings_for(last, requested(NOW, 2), elsewhere),
            (
                stopped(NOW - DAY),
                WARNING.LoggedElsewhere(),
                overdue(1, NOW - 4 * DAY),
                WARNING.PathsUnreadable(2),
            ),
        )
        not_given = WARNING.TranscriptPlace.NOT_GIVEN
        self.assertEqual(
            warnings_for(saved(NOW), WARNING.RequestFailed("why"), not_given),
            (
                WARNING.CheckFailed("why"),
                WARNING.CheckFailed("Claude Code named no transcript"),
            ),
        )

    WORDS = (
        (WARNING.CheckFailed("why"), "log check failed: why"),
        (stopped(NOW), "logs not saved since Dec 12"),
        (WARNING.NoSaveOnRecord(), "no record of logs being saved"),
        (WARNING.LoggedElsewhere(), "logs written outside ~/.claude/projects"),
        (WARNING.PathsUnreadable(1), "1 log path unreadable"),
        (WARNING.PathsUnreadable(2), "2 log paths unreadable"),
        (overdue(1, NOW), "1 log unsaved since Dec 12"),
        (overdue(5, NOW), "5 logs unsaved since Dec 12"),
    )

    def test_each_warning_has_its_own_words(self) -> None:
        for warning, text in self.WORDS:
            with self.subTest(text=text):
                self.assertEqual(WARNING.warning_text(warning, UTC), text)

    def test_the_readme_explains_each_warning_in_the_words_it_shows(self) -> None:
        readme = (TOOL / "README.md").read_text()
        for _, text in self.WORDS:
            if text.startswith("1 "):  # the README gives the plural
                continue
            words = text.replace("Dec 12", "<day>").replace(": why", ": <reason>")
            words = f"<n>{words[1:]}" if words[0].isdigit() else words
            with self.subTest(words=words):
                self.assertIn(f"`{words}`", readme)


class CheckingFromEverySession(unittest.TestCase):
    """What the status line does on each refresh."""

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
        return WARNING.request_save_and_warn(transcript, self.home, lambda: self.now)

    def test_many_sessions_share_one_request(self) -> None:
        for _session in range(5):
            self.assertEqual(self.check(), ())
        self.assertEqual(self.started, [NOW])

    def test_a_script_that_never_saves_warns_after_ten_minutes_and_keeps_trying(self) -> None:
        warned_at = None
        for refresh in range(200):
            self.now = NOW + refresh * 5
            if self.check() and warned_at is None:
                warned_at = self.now - NOW
        self.assertEqual(warned_at, 10 * MINUTE)
        self.assertEqual([at - NOW for at in self.started], [0, 300, 600, 900])
        self.assertEqual(self.check(), (WARNING.NoSaveOnRecord(),))

    def test_dead_saves_are_warned_about_however_short_the_sessions(self) -> None:
        shown = []
        for session in range(16):
            for refresh in range(10):  # 50 seconds, every three hours
                self.now = NOW + session * 3 * 3600 + refresh * 5
                shown.append(bool(self.check()))
        self.assertEqual(shown, [False] * 20 + [True] * 140)

    def test_waking_from_sleep_with_a_request_unanswered_shows_nothing(self) -> None:
        self.check()
        self.now = NOW + 3 * DAY
        self.assertEqual(self.check(), ())

    def test_a_request_that_cannot_be_written_warns_at_once_and_starts_nothing(self) -> None:
        (self.home / ".local").write_text("a file where the state folder belongs")
        (warning,) = self.check()
        self.assertIsInstance(warning, WARNING.CheckFailed)
        self.assertIn("Not a directory", warning.reason)
        self.assertEqual(self.started, [])

    def test_a_request_file_that_cannot_be_read_counts_as_none(self) -> None:
        self.check()
        written = [p for p in self.paths.record.parent.iterdir() if p.suffix == ".json"]
        self.assertEqual(len(written), 1)
        self.assertEqual(written[0].stat().st_mode & 0o777, 0o600)
        for text in ("", "[]", '{"latest_requested_at": "now", "earlier_unanswered_count": 2}'):
            with self.subTest(text=text):
                written[0].write_text(text)
                self.assertEqual(self.check(), ())
                self.assertEqual(json.loads(written[0].read_text())["earlier_unanswered_count"], 0)

    def test_a_live_folder_reached_through_a_link_is_not_elsewhere(self) -> None:
        real = self.home / "moved"
        real.mkdir()
        self.paths.live.parent.mkdir()
        os.symlink(real, self.paths.live)
        for folder in (real, self.paths.live):
            with self.subTest(folder=folder.name):
                transcript = folder / "p" / "1.jsonl"
                self.assertIs(
                    WARNING.place_of(transcript, self.paths.live),
                    WARNING.TranscriptPlace.IN_LIVE_FOLDER,
                )

    def test_a_folder_spelled_in_another_case_is_the_same_folder(self) -> None:
        self.paths.live.mkdir(parents=True)
        shouted = self.home / ".CLAUDE" / "projects"
        if not shouted.exists():
            self.skipTest("this disk tells .CLAUDE from .claude")
        place = WARNING.place_of(shouted / "new" / "1.jsonl", self.paths.live)
        self.assertIs(place, WARNING.TranscriptPlace.IN_LIVE_FOLDER)

    def test_a_place_that_is_not_there_yet_is_judged_by_its_path(self) -> None:
        transcript = self.paths.live / "new" / "1.jsonl"
        for made in (False, True):
            with self.subTest(live_folder_made=made):
                if made:
                    self.paths.live.mkdir(parents=True)
                self.assertIs(
                    WARNING.place_of(transcript, self.paths.live),
                    WARNING.TranscriptPlace.IN_LIVE_FOLDER,
                )
                self.assertIs(
                    WARNING.place_of(self.home / "other" / "1.jsonl", self.paths.live),
                    WARNING.TranscriptPlace.ELSEWHERE,
                )


if __name__ == "__main__":
    unittest.main()
