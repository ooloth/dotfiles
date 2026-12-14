"""Tests for the difftool and mergetool that tools/git/config/config defines.

Run with: uv run --locked pytest tools/git/tests/test_config.py

Each test runs real git in a throwaway repo, with GIT_CONFIG_GLOBAL pointing at the repo's git
config and a stand-in `nvim` first on PATH. The stand-in records the arguments and environment git
starts it with, writes the merge result to a path the test chooses, and exits with the status the
test chooses, so each case acts out what a person does in Neovim without starting one. Each test
class writes the stand-in once, into a folder it then makes read-only.
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
GIT_CONFIG = REPO / "tools" / "git" / "config" / "config"

# A name Neovim would read as an Ex command, with a space a shell would split on
FILE_NAME = "+x y.txt"

NVIM_STUB = """#!/bin/bash
{
  printf 'NVIM_APPNAME=%s\\n' "${NVIM_APPNAME-<unset>}"
  printf 'GIT_EXTERNAL_DIFF=%s\\n' "${GIT_EXTERNAL_DIFF-<unset>}"
  for arg in "$@"; do printf 'arg=%s\\n' "$arg"; done
} > "${STUB_LOG}"
if [[ -n "${STUB_WRITE:-}" ]]; then
  # Without trustExitCode, git judges a merge by MERGED's whole-second mtime, so a write in the
  # second git wrote the file looks unchanged. Waiting makes a save count as one under any config.
  sleep 1
  printf '%s' "${STUB_CONTENT}" > "${STUB_WRITE}"
fi
exit "${STUB_EXIT:-0}"
"""


def write_stub(folder: Path) -> Path:
    """Write the `nvim` stand-in into `folder`, then make the folder read-only, so tests that share
    it can't change what the others run."""
    folder.mkdir(parents=True)
    stub = folder / "nvim"
    stub.write_text(NVIM_STUB)
    stub.chmod(0o755)
    folder.chmod(0o555)
    return folder


@dataclass(frozen=True)
class Run:
    status: int
    output: str
    nvim_env: dict[str, str]
    nvim_args: list[str]


class GitRepo:
    """A throwaway repo whose git reads only the repo's git config and finds the stand-in nvim."""

    def __init__(self, root: Path, stubs: Path) -> None:
        self.path = root / "repo"
        self.path.mkdir()
        self._log = root / "nvim.log"
        self._env = {
            "HOME": str(root),
            "PATH": f"{stubs}:/usr/bin:/bin:/opt/homebrew/bin",
            "GIT_CONFIG_GLOBAL": str(GIT_CONFIG),
            "GIT_CONFIG_NOSYSTEM": "1",
            "STUB_LOG": str(self._log),
        }
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str, extra_env: dict[str, str] | None = None) -> Run:
        env = {**self._env, **(extra_env or {})}
        self._log.unlink(missing_ok=True)
        result = subprocess.run(
            ["git", "-c", "commit.gpgsign=false", *args],
            cwd=self.path,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
        env_lines: dict[str, str] = {}
        args_seen: list[str] = []
        if self._log.exists():
            for line in self._log.read_text().splitlines():
                if line.startswith("arg="):
                    args_seen.append(line.removeprefix("arg="))
                else:
                    key, _, value = line.partition("=")
                    env_lines[key] = value
        return Run(result.returncode, result.stdout + result.stderr, env_lines, args_seen)

    def commit_file(self, content: str, message: str) -> None:
        (self.path / FILE_NAME).write_text(content)
        self.git("add", "--", FILE_NAME)
        self.git("commit", "-qm", message)

    def conflict(self) -> None:
        """Leave FILE_NAME conflicted between main and a branch that changed the same line."""
        self.commit_file("base\n", "base")
        self.git("switch", "-qc", "other")
        self.commit_file("theirs\n", "theirs")
        self.git("switch", "-q", "main")
        self.commit_file("ours\n", "ours")
        self.git("merge", "-q", "other")

    def status(self) -> str:
        return self.git("status", "--porcelain", "--", FILE_NAME).output.strip()

    def mergetool(self, *, write: str | None, exit_status: int) -> Run:
        extra = {"STUB_EXIT": str(exit_status)}
        if write is not None:
            extra |= {"STUB_WRITE": str(self.path / FILE_NAME), "STUB_CONTENT": write}
        return self.git("mergetool", "--no-prompt", extra_env=extra)


class GitToolTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._stubs_tmp = tempfile.TemporaryDirectory()
        cls.stubs = write_stub(Path(cls._stubs_tmp.name) / "stubs")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._stubs_tmp.cleanup()  # resets the read-only folder's permissions first

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = GitRepo(Path(self._tmp.name), self.stubs)

    def tearDown(self) -> None:
        self._tmp.cleanup()


class DifftoolTest(GitToolTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.repo.commit_file("committed\n", "base")
        (self.repo.path / FILE_NAME).write_text("edited\n")

    def test_difftool_opens_the_nvim_ide_config(self) -> None:
        run = self.repo.git("difftool", "-y")
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.nvim_env["NVIM_APPNAME"], "nvim-ide")

    def test_difftool_hides_its_external_diff_from_neovim(self) -> None:
        # Otherwise every `git diff` a Neovim plugin runs starts another, hidden difftool
        run = self.repo.git("difftool", "-y")
        self.assertEqual(run.nvim_env["GIT_EXTERNAL_DIFF"], "<unset>")

    def test_difftool_passes_the_files_after_double_dash(self) -> None:
        run = self.repo.git("difftool", "-y")
        self.assertEqual(run.nvim_args[:2], ["-d", "--"])
        self.assertEqual(run.nvim_args[3], FILE_NAME)
        self.assertEqual(len(run.nvim_args), 4)

    def test_difftool_opens_without_asking(self) -> None:
        run = self.repo.git("difftool")
        self.assertNotIn("Launch", run.output)


class MergetoolTest(GitToolTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.repo.conflict()

    def test_mergetool_passes_merged_local_base_remote_after_double_dash(self) -> None:
        run = self.repo.mergetool(write="resolved\n", exit_status=0)
        self.assertEqual(run.nvim_args[:4], ["-d", "-c", "wincmd J", "--"])
        self.assertEqual(run.nvim_args[4], FILE_NAME)
        self.assertIn("_LOCAL_", run.nvim_args[5])
        self.assertIn("_BASE_", run.nvim_args[6])
        self.assertIn("_REMOTE_", run.nvim_args[7])
        self.assertEqual(run.nvim_env["NVIM_APPNAME"], "nvim-ide")

    def test_a_saved_resolution_is_staged(self) -> None:
        run = self.repo.mergetool(write="resolved\n", exit_status=0)
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(self.repo.status(), f'M  "{FILE_NAME}"')

    def test_a_merge_aborted_after_saving_stays_unmerged(self) -> None:
        run = self.repo.mergetool(write="half resolved\n", exit_status=1)
        self.assertNotEqual(run.status, 0, run.output)
        self.assertEqual(self.repo.status(), f'UU "{FILE_NAME}"')

    def test_a_merge_quit_with_markers_left_stays_unmerged_and_shows_them(self) -> None:
        run = self.repo.mergetool(write=None, exit_status=0)
        self.assertNotEqual(run.status, 0, run.output)
        self.assertEqual(self.repo.status(), f'UU "{FILE_NAME}"')
        self.assertIn(f"{FILE_NAME}:1:<<<<<<< ", run.output)

    def test_a_refused_merge_keeps_the_half_resolved_file_beside_it(self) -> None:
        # git moves its backup over MERGED when the tool fails, so the edits survive only in the copy
        half_resolved = "kept this line\n<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> other\n"
        run = self.repo.mergetool(write=half_resolved, exit_status=0)
        self.assertEqual(self.repo.status(), f'UU "{FILE_NAME}"')
        self.assertEqual((self.repo.path / f"{FILE_NAME}.unresolved").read_text(), half_resolved)
        self.assertIn(f"{FILE_NAME}.unresolved", run.output)


if __name__ == "__main__":
    unittest.main()
