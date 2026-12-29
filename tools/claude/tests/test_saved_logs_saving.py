"""Tests for tools/claude/saved_logs/saving.py, which runs one save at a time in its own process.

Run with: uv run --locked pytest tools/claude/tests/test_saved_logs_saving.py

Every test uses a temporary home. Killing, overlapping and hanging saves are real processes.
"""

from __future__ import annotations

import contextlib
import io
import signal
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from log_home import (  # noqa: E402
    COPYING,
    LAST,
    SESSION,
    TOOL,
    WAIT_LIMIT_S,
    HomeTest,
    wait_until,
)
from saved_logs import saving as SAVING  # noqa: E402
from saved_logs import state_file as STATE  # noqa: E402


class RecordingASave(HomeTest):
    def run_save(self) -> SAVING.SaveRun:
        with mock.patch.object(SAVING, "SETTLE_S", 0):
            return SAVING.run_save(self.home.paths)

    def test_a_completed_save_is_read_back_as_written_and_only_by_me(self) -> None:
        self.home.block("blocked")
        self.home.write("blocked/a.jsonl", b"one\n")
        self.home.write("b/b.jsonl", b"one\n")
        run = self.run_save()
        assert isinstance(run, SAVING.Finished)
        self.assertEqual(LAST.read_last_save(self.home.paths.record), run.completed)
        self.assertEqual([u.log for u in run.completed.unsaved_logs], ["blocked/a.jsonl"])
        self.assertEqual(self.home.paths.record.stat().st_mode & 0o777, 0o600)

    def test_a_logs_first_failure_time_survives_later_saves(self) -> None:
        self.home.block("blocked")
        self.home.write("blocked/a.jsonl", b"one\n")
        for at in (1000.0, 2000.0):
            with mock.patch.object(COPYING.time, "time", return_value=at):
                self.run_save()
        last = LAST.read_last_save(self.home.paths.record)
        assert isinstance(last, LAST.CompletedSave)
        self.assertEqual([u.unsaved_since for u in last.unsaved_logs], [1000.0])

    def test_a_save_that_fails_says_why_and_leaves_the_record_alone(self) -> None:
        self.run_save()
        worked = LAST.read_last_save(self.home.paths.record)
        refused = PermissionError(13, "Permission denied")
        for step in ("save_logs", "write_json"):
            with self.subTest(step=step), mock.patch.object(SAVING, step, side_effect=refused):
                run = self.run_save()
                assert isinstance(run, SAVING.Failed)
                self.assertIn("Permission denied", run.reason)
                self.assertEqual(LAST.read_last_save(self.home.paths.record), worked)

    def test_a_failed_write_leaves_no_temporary_file(self) -> None:
        state = self.home.root / "state"
        (state / "record.json").mkdir(parents=True)
        with self.assertRaises(OSError):
            STATE.write_json(state / "record.json", {"a": 1})
        self.assertEqual([path.name for path in state.iterdir()], ["record.json"])

    def test_a_damaged_record_is_kept_with_its_reason_and_replaced(self) -> None:
        self.home.paths.record.parent.mkdir(parents=True)
        self.home.paths.record.write_text('{"finished_at": "soon"}')
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.run_save()
        self.assertIn("could not be read: ", said.getvalue())
        self.assertEqual(self.home.paths.unreadable_record.read_text(), '{"finished_at": "soon"}')
        self.assertIsInstance(LAST.read_last_save(self.home.paths.record), LAST.CompletedSave)


class StartingASave(HomeTest):
    def start(self) -> None:
        SAVING.start_save(self.home.root)
        wait_until(self.home.paths.record.exists, "the save recorded how it went")

    def test_its_errors_go_to_a_file_only_i_can_read(self) -> None:
        self.home.paths.record.parent.mkdir(parents=True)
        self.home.paths.record.with_name("session-logs.lock").write_text('"p/a.jsonl"\n')
        self.start()
        self.assertIn(
            "a save was ended while working on p/a.jsonl", self.home.paths.errors.read_text()
        )
        self.assertEqual(self.home.paths.errors.stat().st_mode & 0o777, 0o600)

    def test_it_runs_when_that_file_cannot_be_opened(self) -> None:
        self.home.paths.errors.mkdir(parents=True)
        self.start()

    def test_that_file_starts_again_once_it_is_large(self) -> None:
        self.home.paths.errors.parent.mkdir(parents=True)
        self.home.paths.errors.write_bytes(b"x" * (SAVING.ERRORS_KEPT_BYTES + 1))
        self.start()
        self.assertEqual(self.home.paths.errors.read_bytes(), b"")


class SavesAsRealProcesses(HomeTest):
    """Each save is a real process running the script's own functions, with `change` run first."""

    def start(self, change: str = "") -> subprocess.Popen[str]:
        code = (
            "import os, pathlib, signal, sys, time\n"
            f"sys.path.insert(0, {str(TOOL)!r})\n"
            "from saved_logs import copying as COPYING, last_save as LAST, saving as SAVING\n"
            "SAVING.SETTLE_S = 0\n"
            f"home = pathlib.Path({str(self.home.root)!r})\n"
            f"{change}\n"
            "run = SAVING.run_save(LAST.LogPaths.under(home))\n"
            "sys.exit(0 if isinstance(run, SAVING.Finished) else 1)\n"
        )
        process = subprocess.Popen([sys.executable, "-c", code], text=True)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def test_a_save_killed_at_each_step_leaves_every_version_whole_and_the_next_finishes(
        self,
    ) -> None:
        name = f"{SESSION}.jsonl"
        mark = self.home.root / "paused"
        pause = f"(pathlib.Path({str(mark)!r}).touch(), time.sleep(60))"
        steps = {
            "after the copy": (
                "real = COPYING.copy_file\n"
                f"COPYING.copy_file = lambda live, partial: (real(live, partial), {pause})"
            ),
            "between the two renames": (
                "real = COPYING.os.replace\n"
                "def replace(source, target):\n"
                f"    if '.partial' in str(source): {pause}\n"
                "    real(source, target)\n"
                "COPYING.os.replace = replace"
            ),
        }
        self.home.write(name, b"one\ntwo\n")
        self.home.save()
        kept = [b"one\ntwo\n"]
        for number, (step, change) in enumerate(steps.items()):
            with self.subTest(step=step):
                mark.unlink(missing_ok=True)
                newer = b"rewritten %d\n" % number
                self.home.write(name, newer)
                save = self.start(change)
                wait_until(mark.exists, f"the save paused {step}")
                save.kill()
                save.wait()
                for version in kept:
                    self.assertIn(version, self.home.saved_versions(name))
                self.assertEqual(self.start().wait(WAIT_LIMIT_S), 0)
                kept.append(newer)
                self.assertEqual(sorted(self.home.saved_versions(name)), sorted(kept))

    def test_saves_started_together_leave_every_log_saved(self) -> None:
        for number in range(4):
            self.home.write(f"p/{number}.jsonl", b"one\n")
        mark = self.home.root / "started"
        first = self.start(
            "real = COPYING.list_live_logs\n"
            "def listed(live):\n"
            "    logs = real(live)\n"
            f"    pathlib.Path({str(mark)!r}).touch()\n"
            "    time.sleep(0.5)\n"
            "    return logs\n"
            "COPYING.list_live_logs = listed"
        )
        wait_until(mark.exists, "the first save listed the logs")
        self.home.write("p/written-during-the-first.jsonl", b"one\n")
        others = [self.start() for _ in range(4)]
        self.assertEqual([p.wait(WAIT_LIMIT_S) for p in (first, *others)], [0] * 5)
        self.assertTrue(self.home.saved("p/written-during-the-first.jsonl").exists())
        self.assertEqual(self.home.save().copied_count, 0)

    def test_a_save_that_hangs_is_ended_and_the_next_one_runs(self) -> None:
        self.home.write("p/a.jsonl", b"one\n")
        hung = self.start(
            "SAVING.PROCESS_LIMIT_S = 1\nCOPYING.list_live_logs = lambda live: time.sleep(60)"
        )
        self.assertEqual(hung.wait(WAIT_LIMIT_S), -signal.SIGALRM)
        self.assertEqual(self.start().wait(WAIT_LIMIT_S), 0)
        self.assertTrue(self.home.saved("p/a.jsonl").exists())

    def test_a_save_that_waits_too_long_leaves_the_record_alone(self) -> None:
        mark = self.home.root / "holding"
        self.home.write("p/a.jsonl", b"one\n")
        holder = self.start(
            f"COPYING.list_live_logs = lambda live: (pathlib.Path({str(mark)!r}).touch(), time.sleep(60))"
        )
        wait_until(mark.exists, "the first save held the lock")
        self.assertEqual(self.start("SAVING.LOCK_WAIT_S = 0.2").wait(WAIT_LIMIT_S), 1)
        self.assertFalse(self.home.paths.record.exists())
        holder.kill()

    def test_logs_that_hang_keep_no_other_log_from_being_saved(self) -> None:
        for name in "abcdef":
            self.home.write(f"p/{name}.jsonl", b"one\n")
        hang = (
            "SAVING.PROCESS_LIMIT_S = 1\n"
            "real = COPYING._copy_changed\n"
            "COPYING._copy_changed = lambda paths, name: ("
            "time.sleep(60) if name[2] in 'bce' else real(paths, name))"
        )
        for _ in range(4):
            self.assertEqual(self.start(hang).wait(WAIT_LIMIT_S), -signal.SIGALRM)
        self.home.write("p/f.jsonl", b"one\ntwo\n")
        self.assertEqual(self.start(hang).wait(WAIT_LIMIT_S), -signal.SIGALRM)
        self.assertEqual(sorted(self.home.saved_files()), ["p/a.jsonl", "p/d.jsonl", "p/f.jsonl"])
        self.assertEqual(self.home.saved("p/f.jsonl").read_bytes(), b"one\ntwo\n")
        last = LAST.read_last_save(self.home.paths.record)
        assert isinstance(last, LAST.CompletedSave)
        self.assertEqual([u.log[2] for u in last.unsaved_logs], ["b", "c", "e"])
        self.assertEqual({u.why for u in last.unsaved_logs}, {LAST.WhyUnsaved.ENDED_A_SAVE})

    def test_a_healthy_log_a_shutdown_interrupted_is_saved_next_time(self) -> None:
        self.home.write("p/a.jsonl", b"last turn\n")
        mark = self.home.root / "copying"
        save = self.start(
            f"COPYING._copy_changed = lambda *_: (pathlib.Path({str(mark)!r}).touch(), time.sleep(60))"
        )
        wait_until(mark.exists, "the save was copying the log")
        save.kill()
        save.wait()
        self.assertEqual(self.start().wait(WAIT_LIMIT_S), 0)
        self.assertEqual(self.home.saved("p/a.jsonl").read_bytes(), b"last turn\n")
        last = LAST.read_last_save(self.home.paths.record)
        assert isinstance(last, LAST.CompletedSave)
        self.assertEqual(last.unsaved_logs, ())


if __name__ == "__main__":
    unittest.main()
