#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Tests for tools/claude/related_repos.py, the SessionStart hook that tells a session on the work
laptop where the repos related to its folder's repo are cloned.

Run with: uv run tools/claude/tests/test_related_repos.py

Each test makes a folder of sibling repos, runs the hook with the JSON Claude Code sends on stdin and
the machine's variables in its environment, and reads what it printed.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
HOOK = REPO / "tools" / "claude" / "related_repos.py"
PAIRS = "example-app=example-infra example-infra=example-app"


@dataclass(frozen=True)
class Reply:
    status: int
    stdout: str
    stderr: str

    def context(self) -> str | None:
        """The context the hook adds to the session, or None when it adds none."""
        if not self.stdout:
            return None
        return json.loads(self.stdout).get("hookSpecificOutput", {}).get("additionalContext")

    def message(self) -> str | None:
        """The message the hook shows the user, or None when it shows none."""
        if not self.stdout:
            return None
        return json.loads(self.stdout).get("systemMessage")


def hint(name: str, path: Path) -> str:
    """The line that tells a session about one cloned related repo."""
    return (
        f"Related repo: `{name}` at `{path}`. It is a working checkout that may be on a feature"
        " branch or behind origin. To read origin's current default branch, run"
        " `git -C <path> fetch origin` and then `git -C <path> show origin/HEAD:<file>`. Don't"
        " change its branch or files; to change that repo, add a worktree beside it."
    )


def git(folder: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", "-C", str(folder)]
        + list(args),
        check=True,
        capture_output=True,
    )


class Folders:
    """A folder of sibling repos, and a way to run the hook in one of them."""

    def __init__(self, root: Path) -> None:
        self.repos = root.resolve() / "repos"
        self.repos.mkdir()

    def sibling(self, name: str) -> Path:
        folder = self.repos / name
        folder.mkdir(parents=True)
        return folder

    def run(
        self,
        cwd: Path,
        computer: str | None = "work",
        related: str | None = PAIRS,
        stdin: str | None = None,
    ) -> Reply:
        env = {"PATH": "/usr/bin:/bin"}
        if computer is not None:
            env["COMPUTER"] = computer
        if related is not None:
            env["PRIVATE_RELATED_REPOS"] = related
        payload = (
            stdin
            if stdin is not None
            else json.dumps(
                {"hook_event_name": "SessionStart", "source": "startup", "cwd": str(cwd)}
            )
        )
        result = subprocess.run(
            [sys.executable, str(HOOK)],
            input=payload,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        return Reply(result.returncode, result.stdout, result.stderr)


class WorkLaptop(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folders = Folders(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_names_each_related_repo_in_order_with_where_it_is_cloned(self) -> None:
        app = self.folders.sibling("example-app")
        infra = self.folders.sibling("example-infra")
        docs = self.folders.sibling("example-docs")

        reply = self.folders.run(app, related="example-app=example-infra example-app=example-docs")

        self.assertEqual(reply.status, 0, reply.stderr)
        self.assertEqual(
            reply.context(), f"{hint('example-infra', infra)}\n{hint('example-docs', docs)}"
        )
        self.assertIsNone(reply.message())

    def test_says_a_related_repo_is_not_cloned_where_it_was_looked_for(self) -> None:
        infra = self.folders.sibling("example-infra")

        reply = self.folders.run(infra)

        missing = self.folders.repos / "example-app"
        self.assertEqual(
            reply.context(), f"Related repo: `example-app` is not cloned at `{missing}`."
        )

    def test_a_worktree_finds_related_repos_beside_its_main_checkout(self) -> None:
        app = self.folders.sibling("example-app")
        infra = self.folders.sibling("example-infra")
        git(app, "init", "-q")
        git(app, "commit", "-q", "--allow-empty", "-m", "init")
        worktree = self.folders.repos / "worktrees" / "example-app-feature"
        git(app, "worktree", "add", "-q", "-b", "feature", str(worktree))

        reply = self.folders.run(worktree)

        self.assertEqual(reply.context(), hint("example-infra", infra), reply.stderr)

    def test_each_checkout_worktree_and_clone_a_prefix_starts_gets_its_hints(self) -> None:
        app = self.folders.sibling("example-app")
        infra = self.folders.sibling("example-infra")
        cases = {
            "example-app": ("example-infra", infra),
            "example-app-ticket-186": ("example-infra", infra),
            "example-infra": ("example-app", app),
            "example-infra-ticket-295": ("example-app", app),
        }
        for folder_name, (name, path) in cases.items():
            with self.subTest(folder=folder_name):
                folder = self.folders.repos / folder_name
                folder.mkdir(exist_ok=True)

                reply = self.folders.run(folder)

                self.assertEqual(reply.context(), hint(name, path), reply.stderr)

    def test_an_unset_key_names_the_key_and_adds_nothing(self) -> None:
        infra = self.folders.sibling("example-infra")

        reply = self.folders.run(infra, related=None)

        self.assertEqual(reply.status, 0, reply.stderr)
        self.assertIsNone(reply.context())
        self.assertIn("PRIVATE_RELATED_REPOS is unset", reply.message() or "")

    def test_an_empty_key_prints_nothing(self) -> None:
        infra = self.folders.sibling("example-infra")

        reply = self.folders.run(infra, related="")

        self.assertEqual((reply.status, reply.stdout, reply.stderr), (0, "", ""))

    def test_a_folder_no_prefix_matches_prints_nothing(self) -> None:
        other = self.folders.sibling("unrelated")

        reply = self.folders.run(other)

        self.assertEqual((reply.status, reply.stdout, reply.stderr), (0, "", ""))

    def test_a_pair_without_an_equals_sign_is_named_and_the_others_still_give_hints(self) -> None:
        app = self.folders.sibling("example-app")
        infra = self.folders.sibling("example-infra")

        reply = self.folders.run(app, related="example-app example-app=example-infra")

        self.assertEqual(reply.context(), hint("example-infra", infra), reply.stderr)
        self.assertIn('"example-app"', reply.message() or "")


class OtherMachines(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folders = Folders(Path(self._tmp.name))
        self.infra = self.folders.sibling("example-infra")
        self.folders.sibling("example-app")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_a_personal_mac_or_orb_names_nothing_even_with_pairs_set(self) -> None:
        for computer in ("air", "mini", "orb"):
            with self.subTest(computer=computer):
                reply = self.folders.run(self.infra, computer=computer)

                self.assertEqual((reply.status, reply.stdout, reply.stderr), (0, "", ""))

    def test_an_unknown_machine_is_named_and_gets_no_hints(self) -> None:
        for computer in (None, ""):
            with self.subTest(computer=computer):
                reply = self.folders.run(self.infra, computer=computer)

                self.assertEqual(reply.status, 0, reply.stderr)
                self.assertIsNone(reply.context())
                self.assertIn("COMPUTER", reply.message() or "")


class HookInput(unittest.TestCase):
    def test_input_that_is_not_the_hooks_json_stops_with_what_was_expected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folders = Folders(Path(tmp))
            for stdin in ("not json", "{}", '{"cwd": 3}', "[]"):
                with self.subTest(stdin=stdin):
                    reply = folders.run(folders.repos, stdin=stdin)

                    self.assertNotEqual(reply.status, 0)
                    self.assertEqual(reply.stdout, "")
                    self.assertIn("cwd", reply.stderr)


if __name__ == "__main__":
    unittest.main()
