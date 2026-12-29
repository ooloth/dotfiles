"""Tests for tools/claude/saved_logs/copying.py, which decides what to do with each changed log.

Run with: uv run --locked pytest tools/claude/tests/test_saved_logs_copying.py

No test reads or writes real logs: each one that touches files uses a temporary home.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from log_home import COPYING, LAST, SESSION, Home, HomeTest, no_note  # noqa: E402


class ChoosingWhatToDoWithALog(unittest.TestCase):
    def test_each_kind_and_change_has_its_step(self) -> None:
        added, cut, rewritten = (
            COPYING.LiveChange.ADDED_TO,
            COPYING.LiveChange.CUT_SHORT,
            COPYING.LiveChange.REWRITTEN,
        )
        append_only, in_place = COPYING.LogKind.APPEND_ONLY, COPYING.LogKind.REWRITTEN_IN_PLACE
        expected = {
            (append_only, added): COPYING.SaveStep.REPLACE_SAVED,
            (append_only, cut): COPYING.SaveStep.KEEP_SAVED,
            (append_only, rewritten): COPYING.SaveStep.SET_SAVED_ASIDE,
            (in_place, added): COPYING.SaveStep.REPLACE_SAVED,
            (in_place, cut): COPYING.SaveStep.KEEP_SAVED,
            (in_place, rewritten): COPYING.SaveStep.REPLACE_SAVED,
        }
        for (kind, change), step in expected.items():
            with self.subTest(kind=kind, change=change):
                self.assertEqual(COPYING.choose_step(kind, change), step)

    def test_only_metadata_and_memory_files_are_rewritten_in_place(self) -> None:
        in_place, append_only = COPYING.LogKind.REWRITTEN_IN_PLACE, COPYING.LogKind.APPEND_ONLY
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
                self.assertEqual(COPYING.kind_of(LAST.LogName(name)), kind)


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
        compare = COPYING.compare_contents
        for copied, by_comparison in ((continued, replaced), (replaced, continued)):
            with self.subTest(copied=copied):
                self.home.write(name, b"one\n")
                self.home.save()

                def change_then_compare(new: Path, saved: Path, later: bytes = by_comparison):
                    self.home.write(name, later)
                    return compare(new, saved)

                self.home.write(name, copied)
                with mock.patch.object(COPYING, "compare_contents", change_then_compare):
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
        self.assertEqual((completed.copied_count, completed.unreadable_paths), (0, ()))


class LogsThatChangeInAnyOrder(unittest.TestCase):
    """Whatever Claude Code does to a live transcript or tool result, and whenever saves run, nothing
    a save has seen is lost."""

    changes = st.lists(
        st.tuples(
            st.sampled_from(["append", "empty", "shorten", "rewrite", "touch", "move"]),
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
                    "move": content,
                }[change]
                if change == "move":
                    (home.paths.live / name).unlink()
                    name = f"{name.partition('/')[0]}x/{name.partition('/')[2]}"
                home.write(name, content)
                if then_save:
                    home.save()
                    seen.append(content)
            below = Path(name.partition("/")[2])
            versions = [
                path.read_bytes()
                for folder in home.paths.saved.iterdir()
                for path in (folder / below.parent).glob(f"{below.name}*")
            ]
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
    def test_it_is_recorded_with_its_reason_and_the_others_are_saved(self) -> None:
        self.home.block("-Users-alice-blocked")
        self.home.write("-Users-alice-blocked/a.jsonl", b"one\n")
        self.home.write(f"{SESSION}.jsonl", b"one\n")
        completed = self.home.save()
        self.assertEqual([u.log for u in completed.unsaved_logs], ["-Users-alice-blocked/a.jsonl"])
        self.assertIn("Not a directory", completed.unsaved_logs[0].detail)
        self.assertTrue(self.home.saved(f"{SESSION}.jsonl").exists())

    def test_a_failed_assertion_stops_only_the_log_it_was_about(self) -> None:
        self.home.write("a/one.jsonl", b"one\ntwo\n")
        self.home.write("b/two.jsonl", b"one\n")
        self.home.save()
        self.home.write("a/one.jsonl", b"x\n")
        self.home.write("b/two.jsonl", b"one\ntwo\n")
        # A choice only a bug could make: a shorter log replacing a longer one
        with mock.patch.object(COPYING, "choose_step", lambda *_: COPYING.SaveStep.REPLACE_SAVED):
            completed = self.home.save()
        self.assertEqual([u.log for u in completed.unsaved_logs], ["a/one.jsonl"])
        self.assertIn("shorter", completed.unsaved_logs[0].detail)
        self.assertEqual(self.home.saved("a/one.jsonl").read_bytes(), b"one\ntwo\n")
        self.assertEqual(self.home.saved("b/two.jsonl").read_bytes(), b"one\ntwo\n")

    def test_the_first_failure_time_is_carried_forward_until_the_log_is_saved(self) -> None:
        self.home.block("blocked")
        self.home.write("blocked/a.jsonl", b"one\n")
        with mock.patch.object(COPYING.time, "time", return_value=1000.0):
            first = self.home.save()
        self.home.write("blocked/a.jsonl", b"one\ntwo\n")
        with mock.patch.object(COPYING.time, "time", return_value=2000.0):
            second = self.home.save(first)
        self.assertEqual([u.unsaved_since for u in second.unsaved_logs], [1000.0])
        (self.home.paths.saved / "blocked").unlink()
        self.assertEqual(self.home.save(second).unsaved_logs, ())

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

        with mock.patch.object(COPYING.os, "stat", refuse_saved):
            completed = self.home.save()
        self.assertEqual([u.detail for u in completed.unsaved_logs], ["Permission denied"])
        self.assertEqual(self.home.saved(name).read_bytes(), b"one\n")

    def test_logs_that_use_up_the_time_do_not_keep_the_others_waiting(self) -> None:
        slow = [f"a-slow/{number}.jsonl" for number in range(3)]
        for name in slow:
            self.home.write(name, b"one\n")
        now = [0.0]
        copy = COPYING.copy_file

        def slow_copy(live: Path, partial: Path):
            if "a-slow" in str(live):
                now[0] += COPYING.COPYING_LIMIT_S / 2
                return COPYING.NotSaved(LAST.WhyUnsaved.COPY_FAILED, "slow")
            return copy(live, partial)

        last: LAST.LastSave = LAST.NoSaveYet()
        with (
            mock.patch.object(COPYING, "copy_file", slow_copy),
            mock.patch.object(COPYING.time, "monotonic", lambda: now[0]),
        ):
            for number in range(3):
                self.home.write(f"z-good/{number}.jsonl", b"one\n")
                last = self.home.save(last)
                self.assertEqual(sorted(u.log for u in last.unsaved_logs if u.log in slow), slow)
        # Two 45-second logs used up the first save before it reached the good one
        for number in range(3):
            self.assertTrue(self.home.saved(f"z-good/{number}.jsonl").exists(), number)

    def test_a_saved_log_is_not_listed_as_unsaved_when_time_runs_out(self) -> None:
        self.home.write("p/a.jsonl", b"one\n")
        first = self.home.save()
        self.home.write("p/b.jsonl", b"one\n")
        with mock.patch.object(COPYING, "COPYING_LIMIT_S", 0):
            completed = self.home.save(first)
        self.assertEqual(
            [(u.log, u.why) for u in completed.unsaved_logs],
            [("p/b.jsonl", LAST.WhyUnsaved.NOT_REACHED)],
        )

    def test_a_locked_log_is_saved_and_does_not_stop_the_others(self) -> None:
        if sys.platform != "darwin":
            self.skipTest("only macOS locks files this way")
        locked = self.home.write("p/a.jsonl", b"one\n")
        self.home.write("p/b.jsonl", b"one\n")
        self.home.paths.saved.mkdir(parents=True)
        leftover = self.home.paths.saved / ".partial-1"
        leftover.write_bytes(b"from a save that was ended")
        for path in (locked, leftover):
            os.chflags(path, stat.UF_IMMUTABLE)
            self.addCleanup(lambda path=path: path.exists() and os.chflags(path, 0))
        completed = self.home.save()
        self.assertEqual((completed.copied_count, completed.unsaved_logs), (2, ()))
        self.assertFalse(leftover.exists())

    def test_a_copy_that_fails_while_the_log_exists_leaves_the_saved_one_whole(self) -> None:
        name = f"{SESSION}.jsonl"
        self.home.write(name, b"one\n")
        first = self.home.save()
        self.home.write(name, b"one\ntwo\n")
        cp = subprocess.run

        def fail(command, **kwargs):
            Path(command[-1]).write_bytes(b"o")  # a disk that fills partway
            return cp(
                ["/bin/sh", "-c", "echo 'cp: x: No space left on device' >&2; exit 1"], **kwargs
            )

        with mock.patch.object(COPYING.subprocess, "run", fail):
            completed = self.home.save(first)
        self.assertEqual(
            [u.detail for u in completed.unsaved_logs], ["cp failed: No space left on device"]
        )
        self.assertEqual(self.home.saved_files().keys(), {name})
        self.assertEqual(self.home.saved(name).read_bytes(), b"one\n")

    def test_a_copy_that_hangs_is_ended_at_its_limit(self) -> None:
        pipe = self.home.root / "pipe"
        os.mkfifo(pipe)
        with mock.patch.object(COPYING, "COPY_LIMIT_S", 0.3):
            outcome = COPYING.copy_file(pipe, self.home.root / "copy")
        assert isinstance(outcome, COPYING.NotSaved)
        self.assertEqual(outcome.why, LAST.WhyUnsaved.COPY_FAILED)
        self.assertIn("longer than", outcome.detail)

    def test_a_name_another_version_was_set_aside_under_is_refused(self) -> None:
        name = f"{SESSION}.jsonl"
        for content in (b"one\n", b"two\n", b"three\n"):
            os.utime(self.home.write(name, content), ns=(5_000_000_000, 5_000_000_000))
            if content == b"two\n":  # as long as the first, so only a changed time shows it
                os.utime(self.home.paths.live / name, ns=(6_000_000_000, 6_000_000_000))
            completed = self.home.save()
            os.utime(self.home.saved(name), ns=(5_000_000_000, 5_000_000_000))
        self.assertIn("already holds another version", completed.unsaved_logs[0].detail)
        self.assertEqual(sorted(self.home.saved_versions(name)), [b"one\n", b"two\n"])


class LogsThatEndedASave(HomeTest):
    def test_it_is_tried_after_everything_else_is_recorded(self) -> None:
        for name in ("p/a.jsonl", "p/b.jsonl"):
            self.home.write(name, b"one\n")
        results = COPYING.save_logs(
            self.home.paths, LAST.NoSaveYet(), frozenset({LAST.LogName("p/a.jsonl")}), no_note
        )
        first = next(results)
        self.assertEqual(
            [(u.log, u.why) for u in first.unsaved_logs],
            [("p/a.jsonl", LAST.WhyUnsaved.ENDED_A_SAVE)],
        )
        self.assertTrue(self.home.saved("p/b.jsonl").exists())
        self.assertEqual([r.unsaved_logs for r in results], [()])
        self.assertTrue(self.home.saved("p/a.jsonl").exists())


class LogsDeletedBeforeTheyWereSaved(HomeTest):
    NAME = f"{SESSION}.jsonl"

    def fail_at(self, name: str, at: float) -> LAST.CompletedSave:
        self.home.write(name, b"one\n")
        failed = COPYING.NotSaved(LAST.WhyUnsaved.COPY_FAILED, "Input/output error")
        with (
            mock.patch.object(COPYING, "copy_file", lambda *_: failed),
            mock.patch.object(COPYING.time, "time", return_value=at),
        ):
            return self.home.save()

    def test_one_that_was_unsaved_is_lost_and_stays_listed(self) -> None:
        failed = self.fail_at(self.NAME, 1000.0)
        (self.home.paths.live / self.NAME).unlink()
        completed = self.home.save(self.home.save(failed))
        self.assertEqual(
            [(x.log, x.unsaved_since, x.last_failure) for x in completed.lost_logs],
            [(self.NAME, 1000.0, "Input/output error")],
        )
        self.assertEqual(completed.unsaved_logs, ())

    def test_one_deleted_just_before_its_copy_is_lost(self) -> None:
        live = self.home.write(self.NAME, b"one\n")
        copy = COPYING.copy_file

        def delete_then_copy(source: Path, partial: Path):
            live.unlink()
            return copy(source, partial)

        with mock.patch.object(COPYING, "copy_file", delete_then_copy):
            completed = self.home.save()
        self.assertEqual([x.log for x in completed.lost_logs], [self.NAME])

    def test_one_that_moved_with_its_session_keeps_its_first_time(self) -> None:
        failed = self.fail_at(self.NAME, 1000.0)
        moved = self.NAME.replace("-app/", "-app--wt/")
        new = self.home.paths.live / moved
        new.parent.mkdir()
        (self.home.paths.live / self.NAME).rename(new)
        self.home.block(moved.partition("/")[0])
        completed = self.home.save(failed)
        self.assertEqual(completed.lost_logs, ())
        self.assertEqual(
            [(u.log, u.unsaved_since) for u in completed.unsaved_logs], [(moved, 1000.0)]
        )

    def test_one_in_a_folder_that_cannot_be_read_is_still_unsaved(self) -> None:
        failed = self.fail_at(self.NAME, 1000.0)
        real_lstat, project = os.lstat, self.home.paths.live / self.NAME.partition("/")[0]

        def refuse(path, *args, **kwargs):
            if str(path).startswith(f"{project}/"):
                raise PermissionError(13, "Permission denied", str(path))
            return real_lstat(path, *args, **kwargs)

        listed = COPYING.LiveLogs({}, (LAST.UnreadablePath("p", "Permission denied"),), ())
        with (
            mock.patch.object(COPYING.os, "lstat", refuse),
            mock.patch.object(COPYING, "list_live_logs", lambda _live: listed),
        ):
            completed = self.home.save(failed)
        self.assertEqual(completed.lost_logs, ())
        self.assertEqual([u.unsaved_since for u in completed.unsaved_logs], [1000.0])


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
                mock.patch.object(COPYING.os, "scandir", self.listing_that_raises(error, live)),
            ):
                listed = COPYING.list_live_logs(self.home.paths.live)
                self.assertEqual([f.reason for f in listed.unreadable_paths], reasons)

    def test_a_linked_folder_is_named_apart_from_what_cannot_be_read(self) -> None:
        elsewhere = self.home.root / "elsewhere"
        elsewhere.mkdir()
        (self.home.paths.live / "linked").symlink_to(elsewhere)
        listed = COPYING.list_live_logs(self.home.paths.live)
        self.assertEqual((listed.linked_folders, listed.unreadable_paths), (("linked",), ()))

    def test_a_pipe_and_a_file_that_cannot_be_looked_up_are_reported(self) -> None:
        refused = self.home.write("p/refused.jsonl", b"one\n")
        os.mkfifo(self.home.paths.live / "p" / "pipe")
        (self.home.paths.live / "p" / "dangling").symlink_to(self.home.root / "nothing")
        real_stat = os.stat

        def refuse(path, *args, **kwargs):
            if str(path) == str(refused):
                raise PermissionError(13, "Permission denied")
            return real_stat(path, *args, **kwargs)

        with mock.patch.object(COPYING.os, "stat", refuse):
            listed = COPYING.list_live_logs(self.home.paths.live)
        self.assertEqual(
            {f.path: f.reason for f in listed.unreadable_paths},
            {"p/pipe": "not a regular file", "p/refused.jsonl": "Permission denied"},
        )


if __name__ == "__main__":
    unittest.main()
