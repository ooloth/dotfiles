"""Tests for tools/claude/session_logs.py, the command that saves session logs and says how it went.

Run with: uv run --locked pytest tools/claude/tests/test_session_logs.py

Every test uses a temporary home, so none reads or writes real logs.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS), str(TESTS.parent)]
import session_logs as COMMAND  # noqa: E402
from log_home import (  # noqa: E402
    SESSION,
    TOOL,
    WAIT_LIMIT_S,
    HomeTest,
    wait_until,
)
from saved_logs import saving as SAVING  # noqa: E402
from scratch_home import uv_env  # noqa: E402

SCRIPT = TOOL / "session_logs.py"
SETTINGS = TOOL / "config" / "settings.json"


class TheHookCommand(HomeTest):
    """The command settings.json runs, taken from the file and run as Claude Code runs it, in a home
    whose Repos/ooloth/dotfiles is this checkout."""

    def setUp(self) -> None:
        super().setUp()
        repos = self.home.root / "Repos" / "ooloth"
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

    def run_command(self, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["/bin/sh", "-c", self.command],
            input="{}",
            capture_output=True,
            text=True,
            check=False,
            env={
                "PATH": os.environ["PATH"],
                "HOME": str(self.home.root),
                **uv_env(),
                **env,
            },
        )

    def test_it_returns_silently_before_its_save_has_finished(self) -> None:
        self.home.write(f"{SESSION}.jsonl", b"one\n")
        done = self.run_command()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        # The save waits SETTLE_S before it starts, so nothing can be saved yet
        self.assertFalse(self.home.saved(f"{SESSION}.jsonl").exists())
        wait_until(self.home.paths.record.exists, "the save recorded how it went")
        self.assertTrue(self.home.saved(f"{SESSION}.jsonl").exists())

    def test_every_failure_exits_1_so_claude_can_finish_its_turn(self) -> None:
        # uv exits 2 for its own errors, and a Stop hook that exits 2 keeps Claude working
        # (https://code.claude.com/docs/en/hooks, read 2026-12-29)
        with self.subTest("uv finds no Python"):
            self.assertEqual(
                self.run_command(UV_PYTHON_INSTALL_DIR=str(self.home.root)).returncode, 1
            )
        with self.subTest("the script is missing"):
            self.checkout.unlink()
            self.assertEqual(self.run_command().returncode, 1)

    def test_its_save_outlives_the_hooks_process_group(self) -> None:
        self.home.write(f"{SESSION}.jsonl", b"one\n")
        hook = subprocess.Popen(
            ["/bin/sh", "-c", self.command],
            stdin=subprocess.DEVNULL,
            env={"PATH": os.environ["PATH"], "HOME": str(self.home.root), **uv_env()},
            start_new_session=True,
        )
        self.assertEqual(hook.wait(WAIT_LIMIT_S), 0)
        with contextlib.suppress(ProcessLookupError):  # nothing was left in the group to end
            os.killpg(hook.pid, signal.SIGKILL)
        wait_until(self.home.saved(f"{SESSION}.jsonl").exists, "the save finished")


class RunningItByHand(HomeTest):
    def run_script(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env={"HOME": str(self.home.root), "PATH": os.environ["PATH"]},
            capture_output=True,
            text=True,
            check=False,
        )

    def test_saving_exits_0_only_when_everything_is_saved(self) -> None:
        self.home.write("a/a.jsonl", b"one\n")
        done = self.run_script("--save")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("1 copied", done.stdout)
        self.home.block("blocked")
        self.home.write("blocked/a.jsonl", b"one\n")
        done = self.run_script("--save")
        self.assertEqual(done.returncode, 1)
        self.assertIn("blocked/a.jsonl (Not a directory)", done.stdout)

    def test_a_save_that_fails_says_why_in_one_line(self) -> None:
        (self.home.root / ".local").write_text("a file where the state folder belongs")
        done = self.run_script("--save")
        self.assertEqual(done.returncode, 1)
        self.assertIn("the save failed: ", done.stderr)
        self.assertEqual(len(done.stderr.splitlines()), 1)

    def test_a_save_that_gives_up_waiting_does_not_report_the_last_one_as_its_own(self) -> None:
        run = SAVING.AnotherSaveRunning(150.0)
        said, printed = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(COMMAND, "run_save", lambda *_: run),
            contextlib.redirect_stderr(said),
            contextlib.redirect_stdout(printed),
        ):
            self.assertEqual(COMMAND.main(["--save"], self.home.root), 1)
        self.assertIn("another save ran for 150 seconds", said.getvalue())
        self.assertEqual(printed.getvalue(), "")

    def test_the_report_says_that_saving_has_stopped_and_shows_recent_errors(self) -> None:
        self.assertNotIn("has stopped", self.run_script().stdout)
        state = self.home.paths.record.parent
        state.mkdir(parents=True)
        request = {"latest_requested_at": time.time(), "earlier_unanswered_count": 2}
        (state / "session-logs-request.json").write_text(json.dumps(request))
        self.home.paths.errors.write_text("Dec 29 11:35 the save failed: why\n")
        done = self.run_script()
        self.assertEqual(done.returncode, 0)
        self.assertIn("Saving has stopped. To see why, run this again with --save.", done.stdout)
        self.assertIn("the save failed: why", done.stdout)

    def test_help_explains_each_flag_and_a_mistake_starts_nothing(self) -> None:
        done = self.run_script("--help")
        self.assertEqual(done.returncode, 0)
        for flag in ("--save", "--hook"):
            self.assertIn(flag, done.stdout)
        for args in (["--sa"], ["--ho"], ["--hok"], ["--save", "--hook"], ["now"]):
            with self.subTest(args=args):
                self.assertEqual(self.run_script(*args).returncode, 2)
        self.assertFalse((self.home.root / ".local").exists())


if __name__ == "__main__":
    unittest.main()
