"""Tests for tools/claude/saved_logs/last_save.py, which reads and describes how the last save went.

Run with: uv run --locked pytest tools/claude/tests/test_saved_logs_last_save.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from log_home import LAST, TOOL  # noqa: E402
from saved_logs.state_file import UnixSeconds  # noqa: E402

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "session-logs-record.json"
FINISHED_AT = 1798560210.4
EXPECTED = LAST.CompletedSave(
    finished_at=UnixSeconds(FINISHED_AT),
    copied_count=3,
    kept_fuller=(LAST.LogName("-Users-alice-app/emptied.jsonl"),),
    unsaved_logs=(
        LAST.UnsavedLog(
            LAST.LogName("-Users-alice-app/1.jsonl"),
            UnixSeconds(1798387410.0),
            LAST.WhyUnsaved.COPY_FAILED,
            "Permission denied",
        ),
        LAST.UnsavedLog(
            LAST.LogName("-Users-alice-app/2.jsonl"),
            UnixSeconds(1798560100.0),
            LAST.WhyUnsaved.NOT_REACHED,
            "the save ran out of time",
        ),
        LAST.UnsavedLog(
            LAST.LogName("-Users-alice-app/3.jsonl"),
            UnixSeconds(1798560100.0),
            LAST.WhyUnsaved.ENDED_A_SAVE,
            "a save was ended while working on it",
        ),
    ),
    lost_logs=(
        LAST.LostLog(
            LAST.LogName("-Users-alice-app/4.jsonl"),
            UnixSeconds(1798000000.0),
            UnixSeconds(1798560210.0),
            "No space left on device",
        ),
    ),
    unreadable_paths=(LAST.UnreadablePath("-Users-alice-app/pipe", "not a regular file"),),
    linked_folders=("linked",),
)


class ReadingTheRecord(unittest.TestCase):
    def test_a_record_an_earlier_version_wrote_is_still_read(self) -> None:
        self.assertEqual(LAST.read_last_save(SAMPLE), EXPECTED)

    def test_one_that_cannot_be_read_says_why_and_a_missing_one_is_not_that(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.json"
            self.assertEqual(LAST.read_last_save(path), LAST.NoSaveYet())
            sample = SAMPLE.read_text()
            for text in (
                "",
                "[]",
                "{}",
                sample.replace("1798560210.4", '"soon"'),
                sample.replace('"copied_count": 3', '"copied_count": Infinity'),
                sample.replace("1798560210.4", "1e300"),
                sample.replace("copy_failed", "reworded"),
            ):
                with self.subTest(text=text[:40]):
                    path.write_text(text)
                    read = LAST.read_last_save(path)
                    assert isinstance(read, LAST.UnreadableRecord)
                    self.assertTrue(read.reason)


class DescribingTheLastSave(unittest.TestCase):
    def test_it_names_everything_that_went_wrong_and_why(self) -> None:
        text = LAST.describe(EXPECTED, UnixSeconds(FINISHED_AT + 2 * 24 * 3600))
        for part in (
            "2 days ago",
            "1.jsonl (Permission denied)",
            "4.jsonl",
            "No space left on device",
            "pipe (not a regular file)",
            "emptied.jsonl",
            "Linked folder, not copied: linked",
        ):
            with self.subTest(part=part):
                self.assertIn(part, text)

    def test_a_record_that_cannot_be_read_is_not_described_as_no_save(self) -> None:
        now = UnixSeconds(FINISHED_AT)
        self.assertIn("No save has finished", LAST.describe(LAST.NoSaveYet(), now))
        self.assertIn("why", LAST.describe(LAST.UnreadableRecord("why"), now))


class LoadingThePackage(unittest.TestCase):
    def test_it_refuses_to_run_without_its_assertions(self) -> None:
        done = subprocess.run(
            [sys.executable, "-O", "-c", "import saved_logs"],
            cwd=TOOL,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("relies on its assertions", done.stderr)


if __name__ == "__main__":
    unittest.main()
