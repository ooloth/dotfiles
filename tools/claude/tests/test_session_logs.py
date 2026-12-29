"""Tests for tools/claude/session_logs.py, which copies Claude Code's session logs with rsync.

Run with: uv run --locked pytest tools/claude/tests/test_session_logs.py

Every test uses a temporary home, so none reads or writes real logs.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
TOOL = TESTS.parent
sys.path[:0] = [str(TESTS), str(TOOL)]
import session_logs as LOGS  # noqa: E402
from scratch_home import uv_env  # noqa: E402

SCRIPT = TOOL / "session_logs.py"
SETTINGS = TOOL / "config" / "settings.json"
LOG = "-Users-alice-app/00000000-0000-4000-8000-000000000001.jsonl"
SUBAGENT = "-Users-alice-app/00000000-0000-4000-8000-000000000001/subagents/agent-1.jsonl"
WAIT_LIMIT_S = 20
DAY_S = 24 * 3600


def wait_until(happened: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_LIMIT_S
    while not happened():
        assert time.monotonic() < deadline, f"waited {WAIT_LIMIT_S} seconds, but not: {what}"
        time.sleep(0.02)


class HomeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.folders = LOGS.LogFolders.under(self.home)
        self.folders.live.mkdir(parents=True)

    def write(self, log: str, content: str) -> Path:
        path = self.folders.live / log
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def saved(self, log: str) -> Path:
        return self.folders.saved / log


@unittest.skipUnless(sys.platform == "darwin", "needs the rsync macOS has")
class Saving(HomeTest):
    def test_a_log_that_grew_is_updated_and_a_deleted_one_stays(self) -> None:
        log, subagent = self.write(LOG, "one\n"), self.write(SUBAGENT, "found\n")
        self.assertIsNone(LOGS.save(self.folders))
        log.write_text("one\ntwo\n")
        shutil.rmtree(subagent.parent.parent)
        self.assertIsNone(LOGS.save(self.folders))
        self.assertEqual(self.saved(LOG).read_text(), "one\ntwo\n")
        self.assertEqual(self.saved(SUBAGENT).read_text(), "found\n")

    def test_every_kind_of_file_is_saved_once_with_its_time(self) -> None:
        session = LOG.removesuffix(".jsonl")
        names = [
            LOG,
            SUBAGENT,
            f"{SUBAGENT.removesuffix('.jsonl')}.meta.json",
            f"{session}/tool-results/a result with spaces.txt",
            "-Users-alice-app/memory/MEMORY.md",
            "-Users-alice-app/.session-aliases",
            "at-the-top.jsonl",
        ]
        for name in names:
            os.utime(self.write(name, "one\n"), (1_798_000_000, 1_798_000_000))
        self.assertIsNone(LOGS.save(self.folders))
        saved = {
            str(path.relative_to(self.folders.saved)): path
            for path in self.folders.saved.rglob("*")
            if path.is_file()
        }
        self.assertEqual(set(saved), set(names))
        # The time is what tells the next save that a log has not changed
        self.assertEqual({path.stat().st_mtime for path in saved.values()}, {1_798_000_000})
        copies = {path.stat().st_ino for path in saved.values()}
        self.assertIsNone(LOGS.save(self.folders))
        self.assertEqual({path.stat().st_ino for path in saved.values()}, copies)

    def test_a_mac_with_no_logs_yet_has_nothing_to_save(self) -> None:
        self.folders.live.rmdir()
        self.assertIsNone(LOGS.save(self.folders))
        self.assertFalse(self.folders.failing_since_file.exists())

    def test_a_locked_or_compressed_log_is_saved_whole(self) -> None:
        locked, compressed = self.write("a/locked.jsonl", "one\n"), self.write("a/big.jsonl", "")
        original = self.home / "original"
        original.write_text("one line of a log\n" * 10_000)
        subprocess.run(
            ["/usr/bin/ditto", "--hfsCompression", str(original), str(compressed)], check=True
        )
        self.assertTrue(compressed.stat().st_flags & 0x20, "the log was not compressed")
        os.chflags(locked, 0x2)
        self.addCleanup(os.chflags, locked, 0)
        self.assertIsNone(LOGS.save(self.folders))
        self.assertEqual(self.saved("a/locked.jsonl").read_text(), "one\n")
        self.assertEqual(self.saved("a/big.jsonl").read_text(), original.read_text())

    def test_an_unreadable_log_is_named_and_the_others_are_saved(self) -> None:
        unreadable = self.write("a/unreadable.jsonl", "one\n")
        unreadable.chmod(0)
        self.write("a/zebra.jsonl", "one\n")
        error = LOGS.save(self.folders)
        assert error is not None
        self.assertIn("a/unreadable.jsonl", error)
        self.assertIn("a/unreadable.jsonl", self.folders.error_file.read_text())
        self.assertTrue(self.saved("a/zebra.jsonl").exists())
        self.assertTrue(self.folders.failing_since_file.exists())

        unreadable.chmod(0o600)
        self.assertIsNone(LOGS.save(self.folders))
        self.assertFalse(self.folders.failing_since_file.exists())

    def test_the_saved_folder_is_closed_to_other_accounts(self) -> None:
        self.write(LOG, "one\n")
        self.folders.live.chmod(0o755)
        self.folders.saved.mkdir(parents=True)
        self.folders.saved.chmod(0o755)
        self.assertIsNone(LOGS.save(self.folders))
        self.assertEqual(self.folders.saved.stat().st_mode & 0o777, 0o700)

    def test_a_failure_before_rsync_starts_is_reported(self) -> None:
        self.folders.saved.parent.mkdir(parents=True)
        self.folders.saved.write_text("a file where the saved folder belongs")
        self.assertIn("File exists", LOGS.save(self.folders) or "")
        self.assertIn("File exists", self.folders.error_file.read_text())

    def test_a_state_folder_that_cannot_be_made_is_reported(self) -> None:
        (self.home / ".local").write_text("a file where the state folder belongs")
        self.assertIn("Not a directory", LOGS.save(self.folders) or "")

    def test_a_save_leaves_one_already_running_to_finish(self) -> None:
        self.write(LOG, "one\n")
        LOGS.note_try(self.folders)
        with self.folders.lock_file.open("a") as lock:
            LOGS.fcntl.flock(lock, LOGS.fcntl.LOCK_EX)
            self.assertEqual(LOGS.save(self.folders), "another save is running")
        self.assertFalse(self.saved(LOG).exists())

    def test_a_frozen_rsync_is_stopped_and_the_next_save_works(self) -> None:
        # A copy this large is still running when both of rsync's processes are frozen
        big = self.write("a/big.jsonl", "")
        with big.open("wb") as file:
            file.truncate(20_000_000_000)
        rsyncs = ["pgrep", "-f", f"rsync .*{self.home}"]
        start_rsync = LOGS._start_rsync

        def start_and_freeze(folders: LOGS.LogFolders) -> subprocess.Popen[str]:
            running = start_rsync(folders)
            wait_until(
                lambda: len(subprocess.check_output(rsyncs).split()) == 2, "rsync has two processes"
            )
            os.killpg(running.pid, signal.SIGSTOP)
            return running

        with (
            mock.patch.object(LOGS, "SAVE_LIMIT_S", 1),
            mock.patch.object(LOGS, "STOP_LIMIT_S", 1),
            mock.patch.object(LOGS, "_start_rsync", start_and_freeze),
        ):
            self.assertEqual(LOGS.save(self.folders), "rsync took longer than 1 seconds")
        self.assertEqual(subprocess.run(rsyncs, capture_output=True, check=False).stdout, b"")
        big.unlink()
        self.write(LOG, "one\n")
        self.assertIsNone(LOGS.save(self.folders))
        self.assertTrue(self.saved(LOG).exists())

    def test_interrupting_a_save_stops_its_rsync(self) -> None:
        with self.write("a/big.jsonl", "").open("wb") as file:
            file.truncate(100_000_000_000)
        save = subprocess.Popen(
            [sys.executable, str(SCRIPT)],
            env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
            stderr=subprocess.DEVNULL,
        )
        rsyncs = ["pgrep", "-f", f"rsync .*{self.home}"]
        wait_until(
            lambda: subprocess.run(rsyncs, capture_output=True, check=False).stdout != b"",
            "rsync started",
        )
        save.send_signal(signal.SIGINT)
        save.wait(WAIT_LIMIT_S)
        self.assertEqual(subprocess.run(rsyncs, capture_output=True, check=False).stdout, b"")

    def test_a_slow_rsync_is_stopped_and_leaves_no_part_of_a_log(self) -> None:
        big = self.write("a/big.jsonl", "")
        with big.open("wb") as file:
            file.truncate(100_000_000_000)
        with mock.patch.object(LOGS, "SAVE_LIMIT_S", 0.5):
            self.assertIn("rsync took longer", LOGS.save(self.folders) or "")
        self.assertEqual([path for path in self.folders.saved.rglob("*") if path.is_file()], [])


class WarningThatSavingFails(HomeTest):
    """Runs the status line's check at chosen times, with each save it starts working or failing."""

    START = 1_798_000_000.0

    def refresh(self, times: list[float], *, saves_work: bool) -> tuple[int, list[float]]:
        """How many saves were started, and the days after the start on which a warning showed."""
        saves = 0

        def start_save(_home: Path) -> None:
            nonlocal saves
            saves += 1
            if saves_work:
                self.folders.failing_since_file.unlink()

        warned = []
        with mock.patch.object(LOGS, "start_save", start_save):
            for now in times:
                was_failing = self.folders.failing_since_file.exists()
                started = saves
                if LOGS.check_saving(self.home, now) is not None:
                    warned.append((now - self.START) / DAY_S)
                if saves > started:  # give what the try wrote the simulated time
                    os.utime(self.folders.lock_file, (now, now))
                    if not was_failing and not saves_work:
                        os.utime(self.folders.failing_since_file, (now, now))
        return saves, warned

    def minutes(self, day: float, count: int) -> list[float]:
        return [self.START + day * DAY_S + minute * 60 for minute in range(count)]

    def test_it_shows_from_the_second_day_in_a_long_session(self) -> None:
        _, warned = self.refresh(self.minutes(0, 3 * 24 * 60), saves_work=False)
        self.assertEqual(warned[0], 2.0)
        self.assertEqual(warned[-1], (3 * 24 * 60 - 1) / (24 * 60))

    def test_it_shows_from_the_second_day_in_one_minute_sessions(self) -> None:
        times = [at for day in range(4) for at in self.minutes(day, 1)]
        _, warned = self.refresh(times, saves_work=False)
        self.assertEqual(warned, [2.0, 3.0])

    def test_nothing_shows_after_days_away_or_a_weekend_asleep_while_saves_work(self) -> None:
        times = self.minutes(0, 60) + self.minutes(3, 60) + self.minutes(12, 60)
        _, warned = self.refresh(times, saves_work=True)
        self.assertEqual(warned, [])

    def test_a_save_is_started_every_five_minutes_at_most(self) -> None:
        saves, _ = self.refresh(
            [self.START + second for second in range(0, 3600, 5)], saves_work=True
        )
        self.assertEqual(saves, 12)

    def warning(self, since: float) -> str | None:
        LOGS.note_try(self.folders)
        os.utime(self.folders.failing_since_file, (since, since))
        with mock.patch.object(LOGS, "start_save"):
            return LOGS.check_saving(self.home, time.time())

    @unittest.skipUnless(sys.platform == "darwin", "needs the rsync macOS has")
    def test_it_names_the_log_and_the_reason(self) -> None:
        self.write(LOG, "one\n").chmod(0)
        self.assertIsNotNone(LOGS.save(self.folders))
        since = time.mktime((2026, 12, 9, 12, 0, 0, 0, 0, -1))
        with mock.patch.object(LOGS.time, "time", lambda: since + 3 * DAY_S):
            self.assertEqual(
                self.warning(since),
                f"logs not all saved since Dec 9: {Path(LOG).name}: Permission denied",
            )

    def test_it_says_when_no_save_ever_finished(self) -> None:
        self.folders.error_file.parent.mkdir(parents=True)
        self.folders.error_file.write_text("2026-11-01 12:00 an older failure\n")
        os.utime(self.folders.error_file, (0, 0))
        warning = self.warning(time.time() - 3 * DAY_S) or ""
        self.assertTrue(warning.endswith(": saves start but never finish"), warning)

    def test_a_reason_about_no_file_is_shown_as_it_is(self) -> None:
        self.folders.error_file.parent.mkdir(parents=True)
        self.folders.error_file.write_text("2026-12-12 12:00 rsync took longer than 120 seconds\n")
        warning = self.warning(time.time() - 3 * DAY_S) or ""
        self.assertTrue(warning.endswith(": rsync took longer than 120 seconds"), warning)


class TheHookCommand(HomeTest):
    """The command settings.json runs, taken from the file and run as Claude Code runs it, in a home
    whose Repos/ooloth/dotfiles is this checkout."""

    def setUp(self) -> None:
        super().setUp()
        repos = self.home / "Repos" / "ooloth"
        repos.mkdir(parents=True)
        self.checkout = repos / "dotfiles"
        self.checkout.symlink_to(TOOL.parent.parent)
        found = {
            hook["command"]
            for entry in json.loads(SETTINGS.read_text())["hooks"]["Stop"]
            for hook in entry["hooks"]
            if "session_logs.py" in hook["command"]
        }
        self.assertEqual(len(found), 1)
        self.command = found.pop()

    def environment(self, **env: str) -> dict[str, str]:
        return {"PATH": os.environ["PATH"], "HOME": str(self.home), **uv_env(), **env}

    def run_command(self, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["/bin/sh", "-c", self.command],
            input="{}",
            capture_output=True,
            text=True,
            check=False,
            env=self.environment(**env),
        )

    def test_it_returns_silently_before_its_save_starts(self) -> None:
        done = self.run_command()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertFalse(self.folders.saved.exists())
        wait_until(self.folders.lock_file.exists, "the save was tried")

    def test_every_failure_exits_1_so_claude_can_finish_its_turn(self) -> None:
        # uv exits 2 when it finds no Python (run 2026-12-29), and a Stop hook that exits 2 keeps
        # Claude working (https://code.claude.com/docs/en/hooks, read 2026-12-29)
        with self.subTest("uv finds no Python"):
            self.assertEqual(self.run_command(UV_PYTHON_INSTALL_DIR=str(self.home)).returncode, 1)
        with self.subTest("the script is missing"):
            self.checkout.unlink()
            self.assertEqual(self.run_command().returncode, 1)

    @unittest.skipUnless(sys.platform == "darwin", "needs the rsync macOS has")
    def test_its_save_outlives_the_hooks_process_group(self) -> None:
        self.write(LOG, "one\n")
        hook = subprocess.Popen(
            ["/bin/sh", "-c", self.command],
            stdin=subprocess.DEVNULL,
            env=self.environment(),
            start_new_session=True,
        )
        self.assertEqual(hook.wait(WAIT_LIMIT_S), 0)
        with contextlib.suppress(ProcessLookupError):  # nothing was left in the group to end
            os.killpg(hook.pid, signal.SIGKILL)
        wait_until(self.saved(LOG).exists, "the save finished")

    @unittest.skipUnless(sys.platform == "darwin", "needs the rsync macOS has")
    def test_what_claude_code_writes_just_after_its_hook_is_saved(self) -> None:
        log = self.write(LOG, "one\n")
        self.assertEqual(self.run_command().returncode, 0)
        time.sleep(0.5)
        log.write_text("one\nthe last message\n")
        wait_until(self.saved(LOG).exists, "the save finished")
        self.assertIn("the last message", self.saved(LOG).read_text())


class RunningItByHand(HomeTest):
    def run_script(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
            capture_output=True,
            text=True,
            check=False,
        )

    @unittest.skipUnless(sys.platform == "darwin", "needs the rsync macOS has")
    def test_it_saves_and_exits_0_only_when_everything_was_saved(self) -> None:
        self.write(LOG, "one\n")
        done = self.run_script()
        self.assertEqual((done.returncode, done.stdout), (0, "Session logs saved.\n"))
        self.assertTrue(self.saved(LOG).exists())
        self.write("a/unreadable.jsonl", "one\n").chmod(0)
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn("a/unreadable.jsonl", done.stdout)

    @unittest.skipUnless(sys.platform == "darwin", "needs the rsync macOS has")
    def test_it_waits_for_a_save_already_running_then_saves(self) -> None:
        self.write(LOG, "one\n")
        LOGS.note_try(self.folders)
        os.utime(self.folders.lock_file, (0, 0))
        with self.folders.lock_file.open("a") as lock:
            LOGS.fcntl.flock(lock, LOGS.fcntl.LOCK_EX)
            running = subprocess.Popen(
                [sys.executable, str(SCRIPT)],
                env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
                stdout=subprocess.PIPE,
                text=True,
            )
            wait_until(lambda: self.folders.lock_file.stat().st_mtime > 0, "it tried to save")
            with self.assertRaises(subprocess.TimeoutExpired):
                running.wait(0.5)
            self.assertFalse(self.saved(LOG).exists())
        self.assertEqual(running.communicate(timeout=WAIT_LIMIT_S)[0], "Session logs saved.\n")
        self.assertTrue(self.saved(LOG).exists())

    def test_help_and_a_mistake_save_nothing(self) -> None:
        done = self.run_script("--help")
        self.assertEqual(done.returncode, 0)
        self.assertIn("--hook", done.stdout)
        for args in (["--ho"], ["--hok"], ["now"]):
            with self.subTest(args=args):
                self.assertEqual(self.run_script(*args).returncode, 2)
        self.assertFalse((self.home / ".local").exists())


if __name__ == "__main__":
    unittest.main()
