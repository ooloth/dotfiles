"""Tests for tools/claude/orca_chat_context.py, the SessionStart hook that tells a session in Orca
where it may change files, and warns when its branch did not start from origin's default branch.

Run with: uv run --locked pytest tools/claude/tests/test_orca_chat_context.py

The hook runs as a separate process, given the Orca variables in its environment and the hook input
on stdin, as Claude Code gives them, but started by this test's Python rather than through `uv run
--script`. Tests of a branch build real git repositories in a temporary folder, with a bare
repository standing in for `origin`, because what matters is what git reports. The decision itself
is a pure function, tested with generated counts.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

SCRIPT = Path(__file__).resolve().parent.parent / "orca_chat_context.py"

CHAT_LINE = "This session runs in Orca's chat (ORCA_AGENT_SESSION_ID is set)."
WORKTREE_LINE = (
    "In Orca, a session changes files only in a worktree that is not its repo's main checkout, "
    "as the use-orca skill says."
)
CHECK_PREFIX = "Could not check whether this branch started from origin's default branch"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Example",
    "GIT_AUTHOR_EMAIL": "example@example.com",
    "GIT_COMMITTER_NAME": "Example",
    "GIT_COMMITTER_EMAIL": "example@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("orca_chat_context", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["orca_chat_context"] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


OCC = load_script()


def git(directory: Path, *args: str) -> str:
    env = {"PATH": os.environ["PATH"], **GIT_ENV}
    done = subprocess.run(
        ["git", "-C", str(directory), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return done.stdout.strip()


class Repos:
    """A bare `origin` with one commit on `main`, a clone of it to work in, and a second clone that
    can push commits the first one only learns of by fetching."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.origin = root / "origin.git"
        self.work = root / "work"
        self.other = root / "other"
        git(root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(root, "clone", "-q", str(self.origin), str(self.work))
        self.commit(self.work, "base")
        git(self.work, "push", "-q", "origin", "main")
        git(self.work, "remote", "set-head", "origin", "--auto")
        git(root, "clone", "-q", str(self.origin), str(self.other))

    def commit(self, directory: Path, subject: str) -> str:
        git(directory, "commit", "-q", "--allow-empty", "-m", subject)
        return git(directory, "rev-parse", "--short", "HEAD")

    def advance_origin(self, count: int) -> None:
        """Push `count` commits to origin from the other clone, then fetch them into work."""
        for number in range(count):
            self.commit(self.other, f"upstream {number}")
        git(self.other, "push", "-q", "origin", "main")
        git(self.work, "fetch", "-q", "origin")

    def worktree(self, name: str, start: str, *, detach: bool = False) -> Path:
        path = self.root / name
        if detach:
            git(self.work, "worktree", "add", "-q", "--detach", str(path), start)
        else:
            git(self.work, "worktree", "add", "-q", "-b", name, str(path), start)
        return path


def run_hook(directory: Path, orca_env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    env = {"PATH": os.environ["PATH"], "HOME": str(directory), **GIT_ENV, **orca_env}
    hook_input = json.dumps({"cwd": str(directory), "hook_event_name": "SessionStart"})
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=hook_input,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


CHAT = {"ORCA_AGENT_SESSION_ID": "session-1"}
PANE = {"ORCA_PANE_KEY": "pane-1"}


class HookTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()

    def repos(self) -> Repos:
        return Repos(self.root)

    def output_lines(self, directory: Path, orca_env: dict[str, str]) -> list[str]:
        done = run_hook(directory, orca_env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        return done.stdout.splitlines()

    def base_lines(self, directory: Path) -> list[str]:
        """The lines a pane session gets beyond the worktree line every Orca session gets."""
        lines = self.output_lines(directory, PANE)
        self.assertEqual(lines[0], WORKTREE_LINE)
        return lines[1:]


class OrcaLinesTest(HookTest):
    def test_a_session_outside_orca_is_told_nothing_even_on_a_stale_branch(self) -> None:
        repos = self.repos()
        repos.advance_origin(2)
        branch = repos.worktree("stale", "main")
        self.assertEqual(self.output_lines(branch, {}), [])

    def test_a_chat_session_is_told_it_is_in_orcas_chat_and_where_it_may_change_files(
        self,
    ) -> None:
        branch = self.repos().worktree("fresh", "origin/main")
        self.assertEqual(self.output_lines(branch, CHAT), [CHAT_LINE, WORKTREE_LINE])

    def test_a_pane_session_is_told_only_where_it_may_change_files(self) -> None:
        branch = self.repos().worktree("fresh", "origin/main")
        self.assertEqual(self.output_lines(branch, PANE), [WORKTREE_LINE])


class BaseWarningTest(HookTest):
    def test_a_branch_started_from_a_local_main_holding_an_unpushed_commit_names_it(self) -> None:
        repos = self.repos()
        unpushed = repos.commit(repos.work, "transmission: update peer port")
        branch = repos.worktree("carried", "main")
        self.assertEqual(
            self.base_lines(branch),
            [
                "This branch holds 1 commit that is on local main but not on origin/main, so it "
                "was likely started from a local main holding unpushed work: "
                f"{unpushed} transmission: update peer port. Before any other work, tell the user "
                "and ask whether that commit belongs on this branch."
            ],
        )

    def test_a_detached_head_on_a_local_main_holding_an_unpushed_commit_is_warned_too(
        self,
    ) -> None:
        repos = self.repos()
        unpushed = repos.commit(repos.work, "local only")
        detached = repos.worktree("detached", "main", detach=True)
        lines = self.base_lines(detached)
        self.assertEqual(len(lines), 1)
        self.assertIn("1 commit that is on local main but not on origin/main", lines[0])
        self.assertIn(f"{unpushed} local only", lines[0])

    def test_more_than_five_carried_commits_lists_the_newest_five_and_counts_the_rest(
        self,
    ) -> None:
        repos = self.repos()
        hashes = [repos.commit(repos.work, f"local {number}") for number in range(7)]
        branch = repos.worktree("carried", "main")
        newest_five = "; ".join(f"{hashes[number]} local {number}" for number in (6, 5, 4, 3, 2))
        self.assertEqual(
            self.base_lines(branch),
            [
                "This branch holds 7 commits that are on local main but not on origin/main, so "
                "it was likely started from a local main holding unpushed work: "
                f"{newest_five}; and 2 more. Before any other work, tell the user and ask whether "
                "those commits belong on this branch."
            ],
        )

    def test_a_branch_with_nothing_of_its_own_behind_origin_is_told_how_far_and_how_to_catch_up(
        self,
    ) -> None:
        repos = self.repos()
        repos.advance_origin(32)
        branch = repos.worktree("stale", "main")
        self.assertEqual(
            self.base_lines(branch),
            [
                "This branch has no commits of its own and is 32 commits behind origin/main, so "
                "its files, the CLAUDE.md this session loaded included, are older than "
                "origin/main. Before any other work, tell the user and offer to run "
                "`git merge --ff-only origin/main`, then to start a new session here so it loads "
                "the current instructions."
            ],
        )

    def test_one_commit_behind_is_counted_in_the_singular(self) -> None:
        repos = self.repos()
        repos.advance_origin(1)
        branch = repos.worktree("stale", "main")
        lines = self.base_lines(branch)
        self.assertEqual(len(lines), 1)
        self.assertIn("is 1 commit behind origin/main", lines[0])

    def test_a_clone_with_no_local_main_still_warns_an_empty_branch_that_is_behind(self) -> None:
        repos = self.repos()
        branch = repos.worktree("stale", "origin/main")
        repos.advance_origin(2)
        git(repos.work, "checkout", "-q", "--detach")
        git(repos.work, "branch", "-q", "-D", "main")
        lines = self.base_lines(branch)
        self.assertEqual(len(lines), 1)
        self.assertIn("no commits of its own and is 2 commits behind origin/main", lines[0])


class NoWarningTest(HookTest):
    def test_a_branch_started_from_the_current_origin_main_gets_no_warning(self) -> None:
        repos = self.repos()
        repos.commit(repos.work, "local only")
        repos.advance_origin(2)
        branch = repos.worktree("fresh", "origin/main")
        self.assertEqual(self.base_lines(branch), [])

    def test_a_branch_with_commits_of_its_own_that_is_behind_gets_no_warning(self) -> None:
        repos = self.repos()
        branch = repos.worktree("feature", "origin/main")
        repos.commit(branch, "the feature")
        repos.advance_origin(3)
        self.assertEqual(self.base_lines(branch), [])

    def test_a_session_on_main_holding_unpushed_commits_gets_no_warning(self) -> None:
        repos = self.repos()
        repos.commit(repos.work, "merged, not pushed yet")
        repos.advance_origin(1)
        self.assertEqual(self.base_lines(repos.work), [])

    def test_a_folder_outside_git_gets_no_warning(self) -> None:
        folder = self.root / "plain"
        folder.mkdir()
        self.assertEqual(self.base_lines(folder), [])

    def test_a_repository_with_no_origin_gets_no_warning(self) -> None:
        folder = self.root / "local"
        git(self.root, "init", "-q", "-b", "main", str(folder))
        git(folder, "commit", "-q", "--allow-empty", "-m", "first")
        self.assertEqual(self.base_lines(folder), [])


class CouldNotCheckTest(HookTest):
    def test_an_origin_without_origin_head_is_named_with_the_command_that_sets_it(self) -> None:
        repos = self.repos()
        git(repos.work, "remote", "set-head", "origin", "--delete")
        branch = repos.worktree("fresh", "origin/main")
        self.assertEqual(
            self.base_lines(branch),
            [
                f"{CHECK_PREFIX}: origin/HEAD is not set. "
                "`git remote set-head origin --auto` sets it."
            ],
        )

    def test_a_git_read_that_fails_is_named_and_the_session_still_starts(self) -> None:
        repos = self.repos()
        empty = self.root / "empty"
        git(self.root, "init", "-q", "-b", "feature", str(empty))
        git(empty, "remote", "add", "origin", str(repos.origin))
        git(empty, "fetch", "-q", "origin")
        git(empty, "remote", "set-head", "origin", "--auto")
        lines = self.base_lines(empty)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith(f"{CHECK_PREFIX}: `git "), lines[0])
        self.assertIn("` failed: ", lines[0])

    def lines_for_raw_input(self, hook_input: str) -> list[str]:
        env = {"PATH": os.environ["PATH"], **PANE}
        done = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=hook_input,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def test_hook_input_with_no_cwd_is_named_and_the_session_still_starts(self) -> None:
        self.assertEqual(
            self.lines_for_raw_input("{}"),
            [WORKTREE_LINE, f"{CHECK_PREFIX}: the hook input has no cwd."],
        )

    def test_hook_input_that_is_not_json_is_named_and_the_session_still_starts(self) -> None:
        self.assertEqual(
            self.lines_for_raw_input("not json"),
            [WORKTREE_LINE, f"{CHECK_PREFIX}: the hook input is not JSON."],
        )


DEFAULT = OCC.DefaultBranch(local="main", remote="origin/main")
COMMIT = OCC.Commit(short_hash="abc1234", subject="a commit")


@st.composite
def snapshots(draw: st.DrawFn) -> Any:
    carried_count = draw(st.integers(min_value=0, max_value=20))
    listed = min(carried_count, OCC.CARRIED_LISTED_MAX)
    return OCC.BranchSnapshot(
        default=DEFAULT,
        carried=tuple(COMMIT for _ in range(listed)),
        carried_count=carried_count,
        own_count=draw(st.integers(min_value=0, max_value=20)),
        behind_count=draw(st.integers(min_value=0, max_value=20)),
    )


class AssessBaseTest(unittest.TestCase):
    @given(snapshots())
    def test_a_warning_appears_exactly_when_commits_are_carried_or_an_empty_branch_is_behind(
        self, snapshot: Any
    ) -> None:
        finding = OCC.assess_base(snapshot)
        carried = snapshot.carried_count > 0
        stale_and_empty = snapshot.own_count == 0 and snapshot.behind_count > 0
        if carried:
            self.assertIsInstance(finding, OCC.CarriesLocalOnlyCommits)
        elif stale_and_empty:
            self.assertIsInstance(finding, OCC.BehindWithNothingOwn)
        else:
            self.assertIsInstance(finding, OCC.BasedOnOrigin)


if __name__ == "__main__":
    unittest.main()
