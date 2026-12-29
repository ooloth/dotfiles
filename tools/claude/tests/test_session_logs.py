"""Tests for tools/claude/session_logs.py, which copies every Claude Code session's logs to a folder
Claude Code never deletes from.

Run with: uv run --locked pytest tools/claude/tests/test_session_logs.py

Every test uses a temporary home, so none reads or writes real logs. The rules are pure functions
tested with examples, saves run against real files, and killing, overlapping and hanging saves are
tested with real processes.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from unittest import mock

from hypothesis import given, settings
from hypothesis import strategies as st

SCRIPT = Path(__file__).resolve().parent.parent / "session_logs.py"
SETTINGS = Path(__file__).resolve().parent.parent / "config" / "settings.json"
SESSION = "-Users-alice-Repos-app/00000000-0000-4000-8000-000000000001"
WAIT_LIMIT_S = 20


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("session_logs", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["session_logs"] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


SL = load_script()


class Home:
    """A temporary home with a live log folder. Each write gets a later modified time than the last,
    as real writes do, without waiting for the clock."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.paths = SL.LogPaths.under(root)
        self.paths.live.mkdir(parents=True)
        self.clock_ns = 1_798_560_208_000_000_000

    def write(self, name: str, content: bytes) -> Path:
        path = self.paths.live / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        self.clock_ns += 1_000_000_007
        os.utime(path, ns=(self.clock_ns, self.clock_ns))
        return path

    def save(self, previous=None):
        return SL.save_logs(self.paths, previous or SL.SaveRecord())

    def saved(self, name: str) -> Path:
        return self.paths.saved / name

    def saved_versions(self, name: str) -> list[bytes]:
        folder = self.saved(name).parent
        return [path.read_bytes() for path in folder.glob(f"{Path(name).name}*")]

    def saved_files(self) -> dict[str, tuple[bytes, int]]:
        return {
            str(path.relative_to(self.paths.saved)): (path.read_bytes(), path.stat().st_mtime_ns)
            for path in self.paths.saved.rglob("*")
            if path.is_file()
        }


class HomeTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Home(Path(tmp.name).resolve())


class ChoosingWhatToDoWithALog(unittest.TestCase):
    def test_each_kind_and_change_has_its_step(self) -> None:
        added, cut, rewritten = (
            SL.LiveChange.ADDED_TO,
            SL.LiveChange.CUT_SHORT,
            SL.LiveChange.REWRITTEN,
        )
        append_only, in_place = SL.LogKind.APPEND_ONLY, SL.LogKind.REWRITTEN_IN_PLACE
        expected = {
            (append_only, added): SL.SaveStep.REPLACE_SAVED,
            (append_only, cut): SL.SaveStep.KEEP_SAVED,
            (append_only, rewritten): SL.SaveStep.SET_SAVED_ASIDE,
            (in_place, added): SL.SaveStep.REPLACE_SAVED,
            (in_place, cut): SL.SaveStep.KEEP_SAVED,
            (in_place, rewritten): SL.SaveStep.REPLACE_SAVED,
        }
        for (kind, change), step in expected.items():
            with self.subTest(kind=kind, change=change):
                self.assertEqual(SL.choose_step(kind, change), step)

    def test_only_metadata_and_memory_files_are_rewritten_in_place(self) -> None:
        in_place, append_only = SL.LogKind.REWRITTEN_IN_PLACE, SL.LogKind.APPEND_ONLY
        for name, kind in {
            f"{SESSION}/subagents/agent-a1.meta.json": in_place,
            "-Users-alice-Repos-app/memory/MEMORY.md": in_place,
            f"{SESSION}.jsonl": append_only,
            f"{SESSION}/subagents/agent-a1.jsonl": append_only,
            f"{SESSION}/subagents/model-calls/calls.jsonl.record": append_only,
            f"{SESSION}/tool-results/toolu_01.txt": append_only,
            "-Users-alice-Repos-app/something-new.bin": append_only,
            "-Users-alice-memory/notes.txt": append_only,
        }.items():
            with self.subTest(name=name):
                self.assertEqual(SL.kind_of(SL.LogName(name)), kind)


class SavingLogs(HomeTest):
    def test_the_saved_folder_holds_the_same_files_that_find_lists(self) -> None:
        names = [
            f"{SESSION}.jsonl",
            f"{SESSION}/subagents/agent-a1.jsonl",
            f"{SESSION}/subagents/agent-a1.meta.json",
            f"{SESSION}/subagents/model-calls/calls.jsonl.record",
            f"{SESSION}/tool-results/toolu_01.txt",
            "-Users-alice-Repos-app/memory/MEMORY.md",
            "-Users-alice-Repos-app/.session-aliases",
            "-Users-alice-Repos-app/a new kind/ünusual name",
            "top-level-file",
        ]
        for name in names:
            self.home.write(name, name.encode())
        self.home.write("-Users-alice-Repos-app/empty.jsonl", b"")

        completed = self.home.save()

        def found(folder: Path) -> list[str]:
            done = subprocess.run(
                ["find", ".", "-type", "f"], cwd=folder, capture_output=True, text=True, check=True
            )
            return sorted(done.stdout.splitlines())

        self.assertEqual(found(self.home.paths.saved), found(self.home.paths.live))
        self.assertEqual(completed.copied_count, len(names) + 1)
        for name in names:
            live, saved = (self.home.paths.live / name).stat(), self.home.saved(name).stat()
            self.assertEqual(
                (saved.st_size, saved.st_mtime_ns), (live.st_size, live.st_mtime_ns), name
            )

    def test_a_saved_log_outlives_the_live_one(self) -> None:
        name = f"{SESSION}.jsonl"
        live = self.home.write(name, b"one\n")
        self.home.save()
        live.unlink()
        completed = self.home.save()
        self.assertEqual(self.home.saved(name).read_bytes(), b"one\n")
        self.assertEqual(completed.unsaved_logs, ())

    def test_a_rewritten_transcript_keeps_both_versions(self) -> None:
        name = f"{SESSION}.jsonl"
        self.home.write(name, b"one\ntwo\n")
        first_ns = self.home.clock_ns
        self.home.save()
        self.home.write(name, b"other\n")
        self.home.save()
        self.assertEqual(self.home.saved(name).read_bytes(), b"other\n")
        self.assertEqual(self.home.saved(f"{name}.before-{first_ns}").read_bytes(), b"one\ntwo\n")

    def test_a_transcript_that_returns_to_an_earlier_version_can_still_change_again(self) -> None:
        name = f"{SESSION}.jsonl"
        self.home.write(name, b"one\n")
        first_ns = self.home.clock_ns
        self.home.save()
        self.home.write(name, b"two\n")
        self.home.save()
        live = self.home.write(name, b"one\n")
        os.utime(live, ns=(first_ns, first_ns))
        self.home.save()
        self.home.write(name, b"three\n")
        completed = self.home.save()
        self.assertEqual(completed.unsaved_logs, ())
        self.assertEqual(sorted(self.home.saved_versions(name)), [b"one\n", b"three\n", b"two\n"])

    def test_a_log_rewritten_between_its_copy_and_the_comparison_loses_nothing_saved(self) -> None:
        name = f"{SESSION}.jsonl"
        continued, replaced = b"one\ntwo\n", b"something longer that replaced it all\n"
        compare = SL.compare_contents
        for copied, by_comparison in ((continued, replaced), (replaced, continued)):
            with self.subTest(copied=copied):
                self.home.write(name, b"one\n")
                self.home.save()

                def change_then_compare(new: Path, saved: Path, later: bytes = by_comparison):
                    self.home.write(name, later)
                    return compare(new, saved)

                self.home.write(name, copied)
                with mock.patch.object(SL, "compare_contents", change_then_compare):
                    self.home.save()
                versions = self.home.saved_versions(name)
                self.assertTrue(any(v.startswith(b"one\n") for v in versions), versions)
                self.assertIn(copied, versions)
                shutil.rmtree(self.home.paths.saved)

    def test_the_saved_folder_is_closed_to_other_accounts_even_if_it_was_open(self) -> None:
        self.home.paths.saved.mkdir(parents=True, mode=0o755)
        self.home.paths.saved.chmod(0o755)
        self.home.write(f"{SESSION}.jsonl", b"one\n")
        self.home.save()
        self.assertEqual(self.home.paths.saved.stat().st_mode & 0o777, 0o700)

    def test_no_live_folder_is_nothing_to_save(self) -> None:
        self.home.paths.live.rmdir()
        completed = self.home.save()
        self.assertEqual((completed.copied_count, completed.unlisted_folders), (0, ()))


class LogsThatChangeInAnyOrder(unittest.TestCase):
    """Whatever Claude Code does to a live log, and whenever saves run, nothing a save has seen is
    lost."""

    changes = st.lists(
        st.tuples(
            st.sampled_from(["append", "empty", "shorten", "rewrite", "touch"]),
            st.binary(min_size=1, max_size=4),
            st.booleans(),
        ),
        max_size=8,
    )

    @given(
        changes=changes,
        name=st.sampled_from([f"{SESSION}.jsonl", f"{SESSION}/tool-results/toolu_01.txt"]),
    )
    @settings(max_examples=60, deadline=None)
    def test_everything_a_save_has_seen_stays_saved(
        self, changes: list[tuple[str, bytes, bool]], name: str
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Home(Path(tmp).resolve())
            content = b"start"
            home.write(name, content)
            home.save()
            seen = [content]
            for change, more, then_save in changes:
                content = {
                    "append": content + more,
                    "empty": b"",
                    "shorten": content[: len(content) // 2],
                    "rewrite": more + content[len(more) + 1 :],
                    "touch": content,
                }[change]
                home.write(name, content)
                if then_save:
                    home.save()
                    seen.append(content)
            versions = home.saved_versions(name)
            for earlier in seen:
                self.assertTrue(
                    any(version.startswith(earlier) for version in versions),
                    f"{earlier!r} is in none of {versions!r}",
                )

            home.save()
            settled = home.saved_files()
            again = home.save()
            self.assertEqual(home.saved_files(), settled)
            self.assertEqual((again.copied_count, again.unsaved_logs), (0, ()))


class LogsThatCannotBeSaved(HomeTest):
    def block(self, project: str) -> None:
        """Put a file where the project's saved folder belongs, which fails for any account."""
        self.home.paths.saved.mkdir(parents=True, exist_ok=True)
        (self.home.paths.saved / project).write_bytes(b"in the way")

    def test_it_is_recorded_with_its_reason_and_the_others_are_saved(self) -> None:
        self.block("-Users-alice-blocked")
        self.home.write("-Users-alice-blocked/a.jsonl", b"one\n")
        self.home.write(f"{SESSION}.jsonl", b"one\n")
        completed = self.home.save()
        self.assertEqual([u.log for u in completed.unsaved_logs], ["-Users-alice-blocked/a.jsonl"])
        self.assertIn("Not a directory", completed.unsaved_logs[0].reason)
        self.assertTrue(self.home.saved(f"{SESSION}.jsonl").exists())

    def test_a_failed_assertion_stops_only_the_log_it_was_about(self) -> None:
        self.home.write("a/one.jsonl", b"one\ntwo\n")
        self.home.write("b/two.jsonl", b"one\n")
        self.home.save()
        self.home.write("a/one.jsonl", b"x\n")
        self.home.write("b/two.jsonl", b"one\ntwo\n")
        # A choice only a bug could make: a shorter log replacing a longer one
        with mock.patch.object(SL, "choose_step", lambda *_: SL.SaveStep.REPLACE_SAVED):
            completed = self.home.save()
        self.assertEqual([u.log for u in completed.unsaved_logs], ["a/one.jsonl"])
        self.assertIn("shorter", completed.unsaved_logs[0].reason)
        self.assertEqual(self.home.saved("a/one.jsonl").read_bytes(), b"one\ntwo\n")
        self.assertEqual(self.home.saved("b/two.jsonl").read_bytes(), b"one\ntwo\n")

    def test_the_first_failure_time_is_carried_forward_until_the_log_is_saved(self) -> None:
        self.block("blocked")
        self.home.write("blocked/a.jsonl", b"one\n")
        with mock.patch.object(SL.time, "time", return_value=1000.0):
            first = self.home.save()
        self.home.write("blocked/a.jsonl", b"one\ntwo\n")
        with mock.patch.object(SL.time, "time", return_value=2000.0):
            second = self.home.save(SL.SaveRecord(first))
        self.assertEqual([u.first_failed_at for u in second.unsaved_logs], [1000.0])
        (self.home.paths.saved / "blocked").unlink()
        self.assertEqual(self.home.save(SL.SaveRecord(second)).unsaved_logs, ())

    def test_a_saved_copy_that_cannot_be_looked_up_is_a_failure_not_a_missing_copy(self) -> None:
        name = f"{SESSION}.jsonl"
        self.home.write(name, b"one\n")
        self.home.save()
        self.home.write(name, b"")
        real_stat = os.stat

        def refuse_saved(path, *args, **kwargs):
            if str(path) == str(self.home.saved(name)):
                raise PermissionError(13, "Permission denied")
            return real_stat(path, *args, **kwargs)

        with mock.patch.object(SL.os, "stat", refuse_saved):
            completed = self.home.save()
        self.assertEqual([u.reason for u in completed.unsaved_logs], ["Permission denied"])
        self.assertEqual(self.home.saved(name).read_bytes(), b"one\n")

    def test_logs_that_use_up_the_time_stay_last_in_line(self) -> None:
        slow = [f"a-slow/{number}.jsonl" for number in range(3)]
        for name in slow:
            self.home.write(name, b"one\n")
        now = [0.0]
        copy = SL.copy_file

        def slow_copy(live: Path, partial: Path) -> None:
            if "a-slow" in str(live):
                now[0] += SL.COPYING_LIMIT_S / 2
                raise subprocess.TimeoutExpired("cp", SL.COPY_LIMIT_S)
            copy(live, partial)

        record = SL.SaveRecord()
        with (
            mock.patch.object(SL, "copy_file", slow_copy),
            mock.patch.object(SL.time, "monotonic", lambda: now[0]),
        ):
            for number in range(3):
                self.home.write(f"z-good/{number}.jsonl", b"one\n")
                completed = self.home.save(record)
                record = SL.SaveRecord(completed)
                self.assertEqual(
                    sorted(u.log for u in completed.unsaved_logs if u.log in slow), slow
                )
                if number > 0:
                    self.assertTrue(self.home.saved(f"z-good/{number}.jsonl").exists(), number)
        # The first save ran out of time before reaching this one, and it was not left behind
        self.assertTrue(self.home.saved("z-good/0.jsonl").exists())

    def test_a_log_deleted_before_its_copy_is_left_out(self) -> None:
        name = f"{SESSION}.jsonl"
        live = self.home.write(name, b"one\n")
        copy = SL.copy_file

        def delete_then_copy(source: Path, partial: Path) -> None:
            live.unlink()
            copy(source, partial)

        with mock.patch.object(SL, "copy_file", delete_then_copy):
            completed = self.home.save()
        self.assertEqual((completed.copied_count, completed.unsaved_logs), (0, ()))


class FoldersThatCannotBeListed(HomeTest):
    def listing_that_raises(self, error: OSError, folder: Path) -> Callable:
        real = os.scandir

        def scandir(path):
            if str(path) == str(folder):
                raise error
            return real(path)

        return scandir

    def test_one_deleted_during_a_save_is_left_out_and_any_other_is_reported(self) -> None:
        live = self.home.write(f"{SESSION}/subagents/agent-a1.jsonl", b"one\n").parent
        for error, reasons in (
            (FileNotFoundError(2, "No such file or directory", str(live)), []),
            (PermissionError(13, "Permission denied", str(live)), ["Permission denied"]),
        ):
            with (
                self.subTest(error=type(error).__name__),
                mock.patch.object(SL.os, "scandir", self.listing_that_raises(error, live)),
            ):
                listed = SL.list_live_logs(self.home.paths.live)
                self.assertEqual([f.reason for f in listed.unlisted_folders], reasons)

    def test_a_linked_folder_is_reported_rather_than_skipped(self) -> None:
        elsewhere = self.home.root / "elsewhere"
        elsewhere.mkdir()
        (self.home.paths.live / "linked").symlink_to(elsewhere)
        listed = SL.list_live_logs(self.home.paths.live)
        self.assertEqual([f.folder for f in listed.unlisted_folders], ["linked"])


class RecordingASave(HomeTest):
    def run_save(self) -> int:
        with mock.patch.object(SL, "SETTLE_S", 0), mock.patch.object(SL.signal, "alarm"):
            return SL.run_save(self.home.paths)

    def test_a_completed_save_is_read_back_as_written_and_only_by_me(self) -> None:
        self.home.paths.saved.mkdir(parents=True)
        (self.home.paths.saved / "blocked").write_bytes(b"in the way")
        self.home.write("blocked/a.jsonl", b"one\n")
        self.home.write("b/b.jsonl", b"one\n")
        self.assertEqual(self.run_save(), 0)
        record = SL.read_record(self.home.paths.record)
        self.assertEqual(record.last_completed.copied_count, 1)
        self.assertEqual([u.log for u in record.last_completed.unsaved_logs], ["blocked/a.jsonl"])
        self.assertIsNone(record.last_crash)
        self.assertEqual(self.home.paths.record.stat().st_mode & 0o777, 0o600)

    def test_a_crash_keeps_when_saving_last_worked(self) -> None:
        self.home.write("a/a.jsonl", b"one\n")
        self.run_save()
        worked = SL.read_record(self.home.paths.record).last_completed
        with mock.patch.object(
            SL, "save_logs", side_effect=PermissionError(13, "Permission denied")
        ):
            self.assertEqual(self.run_save(), 1)
        record = SL.read_record(self.home.paths.record)
        self.assertEqual(record.last_completed, worked)
        self.assertIn("Permission denied", record.last_crash.reason)
        self.run_save()
        self.assertIsNone(SL.read_record(self.home.paths.record).last_crash)

    def test_a_record_that_cannot_be_read_counts_as_none(self) -> None:
        self.home.paths.record.parent.mkdir(parents=True)
        for text in (
            "",
            "{",
            "[]",
            '{"last_completed": {"finished_at": "soon"}}',
            '{"last_crash": 3}',
        ):
            with self.subTest(text=text):
                self.home.paths.record.write_text(text)
                self.assertEqual(SL.read_record(self.home.paths.record), SL.SaveRecord())


def wait_until(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_LIMIT_S
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"gave up waiting until {what}")
        time.sleep(0.02)


class SavesAsRealProcesses(HomeTest):
    """Each save is a real process running the script's own functions, with one step replaced."""

    def start(self, change: str = "") -> subprocess.Popen[str]:
        code = (
            "import sys, importlib.util, os, time, pathlib\n"
            f"spec = importlib.util.spec_from_file_location('session_logs', {str(SCRIPT)!r})\n"
            "SL = importlib.util.module_from_spec(spec)\n"
            "sys.modules['session_logs'] = SL\n"
            "spec.loader.exec_module(SL)\n"
            "SL.SETTLE_S = 0\n"
            f"home = pathlib.Path({str(self.home.root)!r})\n"
            f"{change}\n"
            "sys.exit(SL.run_save(SL.LogPaths.under(home)))\n"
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
                "real = SL.copy_file\n"
                f"SL.copy_file = lambda live, partial: (real(live, partial), {pause})"
            ),
            "between the two renames": (
                "real = SL.os.replace\n"
                "def replace(source, target):\n"
                f"    if str(source).endswith('.partial'): {pause}\n"
                "    real(source, target)\n"
                "SL.os.replace = replace"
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
            "real = SL.list_live_logs\n"
            "def listed(live):\n"
            "    logs = real(live)\n"
            f"    pathlib.Path({str(mark)!r}).touch()\n"
            "    time.sleep(0.5)\n"
            "    return logs\n"
            "SL.list_live_logs = listed"
        )
        wait_until(mark.exists, "the first save listed the logs")
        self.home.write("p/written-during-the-first.jsonl", b"one\n")
        others = [self.start() for _ in range(4)]
        self.assertEqual([p.wait(WAIT_LIMIT_S) for p in (first, *others)], [0] * 5)
        self.assertTrue(self.home.saved("p/written-during-the-first.jsonl").exists())
        self.assertEqual(self.home.save().copied_count, 0)

    def test_a_save_that_hangs_is_ended_and_the_next_one_runs(self) -> None:
        self.home.write("p/a.jsonl", b"one\n")
        hung = self.start("SL.PROCESS_LIMIT_S = 1\nSL.list_live_logs = lambda live: time.sleep(60)")
        self.assertNotEqual(hung.wait(WAIT_LIMIT_S), 0)
        self.assertEqual(self.start().wait(WAIT_LIMIT_S), 0)
        self.assertTrue(self.home.saved("p/a.jsonl").exists())

    def test_a_save_that_waits_too_long_leaves_the_record_alone(self) -> None:
        mark = self.home.root / "holding"
        self.home.write("p/a.jsonl", b"one\n")
        holder = self.start(
            f"SL.list_live_logs = lambda live: (pathlib.Path({str(mark)!r}).touch(), time.sleep(60))"
        )
        wait_until(mark.exists, "the first save held the lock")
        self.assertEqual(self.start("SL.LOCK_WAIT_S = 0.2").wait(WAIT_LIMIT_S), 0)
        self.assertFalse(self.home.paths.record.exists())
        holder.kill()


class TheHookCommand(HomeTest):
    """The command settings.json runs, taken from the file and run as Claude Code runs it, in a home
    whose Repos/ooloth/dotfiles is this checkout."""

    def setUp(self) -> None:
        super().setUp()
        repos = self.home.root / "Repos" / "ooloth"
        repos.mkdir(parents=True)
        self.checkout = repos / "dotfiles"
        self.checkout.symlink_to(SCRIPT.parent.parent.parent)
        found = {
            hook["command"]
            for entry in json.loads(SETTINGS.read_text())["hooks"]["Stop"]
            for hook in entry["hooks"]
            if "session_logs.py" in hook["command"]
        }
        self.assertEqual(len(found), 1)
        self.command = found.pop()

    def run_command(self, **env: str) -> subprocess.CompletedProcess[str]:
        def uv(*args: str) -> str:
            done = subprocess.run(["uv", *args], capture_output=True, text=True, check=True)
            return done.stdout.strip()

        return subprocess.run(
            ["/bin/sh", "-c", self.command],
            input="{}",
            capture_output=True,
            text=True,
            check=False,
            env={
                "PATH": os.environ["PATH"],
                "HOME": str(self.home.root),
                # uv finds its Pythons and its cache under the home folder unless told otherwise
                "UV_PYTHON_INSTALL_DIR": uv("python", "dir"),
                "UV_CACHE_DIR": uv("cache", "dir"),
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
        with self.subTest("uv finds no Python"):
            self.assertEqual(
                self.run_command(UV_PYTHON_INSTALL_DIR=str(self.home.root)).returncode, 1
            )
        with self.subTest("the script is missing"):
            self.checkout.unlink()
            self.assertEqual(self.run_command().returncode, 1)
        with self.subTest("the argument is unknown"):
            self.assertEqual(SL.main(["--hok"], self.home.root), 1)

    def test_the_command_names_the_script_where_u_installs_it(self) -> None:
        self.assertIn(
            "~/Repos/ooloth/dotfiles/tools/claude/session_logs.py", shlex.split(self.command)
        )


class PrintingHowTheLastSaveWent(HomeTest):
    def printed(self) -> str:
        done = subprocess.run(
            [sys.executable, str(SCRIPT)],
            env={"HOME": str(self.home.root), "PATH": os.environ["PATH"]},
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout

    def test_it_names_each_unsaved_log_with_its_reason(self) -> None:
        self.assertIn("No save has finished", self.printed())
        self.home.paths.saved.mkdir(parents=True)
        (self.home.paths.saved / "blocked").write_bytes(b"in the way")
        self.home.write("blocked/a.jsonl", b"one\n")
        with mock.patch.object(SL, "SETTLE_S", 0), mock.patch.object(SL.signal, "alarm"):
            SL.run_save(self.home.paths)
        text = self.printed()
        self.assertIn("blocked/a.jsonl", text)
        self.assertIn("Not a directory", text)


if __name__ == "__main__":
    unittest.main()
