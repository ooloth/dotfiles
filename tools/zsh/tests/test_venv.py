#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Tests for activate_venv in tools/zsh/config/hooks.zsh, which activates the nearest Python virtual
environment when zsh starts and on every cd, including in a shell that can't resolve its folder,
and a check that startup, cd and each prompt start no other process.

Run with: uv run tools/zsh/tests/test_venv.py

Each test builds folders in a temporary directory, with fake activate scripts that set VIRTUAL_ENV,
then starts a bare zsh in one of them, sources the real file, and prints VIRTUAL_ENV. Some cd
somewhere else afterwards, which runs the chpwd hook. Some start zsh in a folder it can't resolve:
a deleted one, or one under a parent it can't search. One traces the shell with xtrace through
activate_venv, find_venv and pause_highlighting_on_relative_pwd, to show that startup, cd and each
prompt start no other process.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hooks_fixtures import (  # noqa: E402  (from the folder inserted on the path above)
    BARE_ENV,
    HIGHLIGHT_HOOK,
    HOOKS,
    TRACE_PS4,
    UTILS,
    make_venv,
    run_or_fail_on_hang,
)


class ActivateVenv(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def venv(self, path: str) -> Path:
        return make_venv(self.root / path)

    def folder(self, path: str) -> Path:
        folder = self.root / path
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def virtual_env(self, start: Path, then: Path | None = None) -> str:
        script = f"source '{UTILS}'\nsource '{HOOKS}'\n"
        if then is not None:
            script += f"cd '{then}'\n"
        script += 'print -r -- "${VIRTUAL_ENV-<none>}"\n'
        result = subprocess.run(
            ["zsh", "-f", "-c", script],
            cwd=start,
            env=BARE_ENV,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return result.stdout.strip()

    def test_a_venv_in_the_starting_folder_is_activated(self) -> None:
        venv = self.venv("project/.venv")
        self.assertEqual(self.virtual_env(self.root / "project"), str(venv))

    def test_the_nearest_venv_above_a_deep_folder_is_activated(self) -> None:
        self.venv("project/.venv")
        nearer = self.venv("project/packages/app/.venv")
        self.assertEqual(
            self.virtual_env(self.folder("project/packages/app/src/module")), str(nearer)
        )

    def test_a_folder_named_venv_counts_when_there_is_no_dot_venv(self) -> None:
        venv = self.venv("project/venv")
        self.assertEqual(self.virtual_env(self.folder("project/src")), str(venv))

    def test_dot_venv_wins_over_venv_in_the_same_folder(self) -> None:
        dot_venv = self.venv("project/.venv")
        self.venv("project/venv")
        self.assertEqual(self.virtual_env(self.root / "project"), str(dot_venv))

    def test_no_venv_anywhere_above_leaves_none_active(self) -> None:
        self.assertEqual(self.virtual_env(self.folder("plain/deep/folder")), "<none>")

    def test_leaving_a_project_deactivates_its_venv(self) -> None:
        self.venv("project/.venv")
        self.assertEqual(
            self.virtual_env(self.root / "project", then=self.folder("elsewhere")), "<none>"
        )

    def test_moving_into_another_project_activates_its_venv(self) -> None:
        self.venv("one/.venv")
        two = self.venv("two/.venv")
        self.assertEqual(self.virtual_env(self.root / "one", then=self.root / "two"), str(two))

    def test_leaving_a_project_runs_its_venvs_deactivate_and_restores_path(self) -> None:
        # Like a real activate script: puts the venv's bin first on PATH, and defines a deactivate
        # that puts PATH back and removes itself. Unsetting VIRTUAL_ENV alone would leave both.
        venv = self.root / "project" / ".venv"
        (venv / "bin").mkdir(parents=True)
        (venv / "bin" / "activate").write_text(
            f'_OLD_PATH="${{PATH}}"\nexport PATH="{venv}/bin:${{PATH}}"\n'
            f'export VIRTUAL_ENV="{venv}"\n'
            'deactivate() { export PATH="${_OLD_PATH}"; unset _OLD_PATH; unset -f deactivate; }\n'
        )
        script = (
            f"source '{UTILS}'\nsource '{HOOKS}'\n"
            'print -r -- "active PATH=${PATH}"\n'
            f"cd '{self.folder('elsewhere')}'\n"
            'print -r -- "left PATH=${PATH} deactivate=${+functions[deactivate]}"\n'
        )
        result = subprocess.run(
            ["zsh", "-f", "-c", script],
            cwd=self.root / "project",
            env=BARE_ENV,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        self.assertEqual(
            result.stdout.splitlines(),
            [f"active PATH={venv}/bin:/usr/bin:/bin", "left PATH=/usr/bin:/bin deactivate=0"],
        )


# Starts zsh in a folder that is deleted after the shell's parent enters it, as when a tmux server
# keeps a worktree's folder after the worktree is removed
IN_A_DELETED_FOLDER = 'cd "$1" && rmdir "$1" && exec zsh -f -c "$2"'

# Starts zsh in "$1/child" after taking search permission off "$1", so the shell can't resolve the
# path of its own folder but can still read the folder itself
UNDER_AN_UNSEARCHABLE_PARENT = 'cd "$1/child" && chmod 600 "$1" && exec zsh -f -c "$2"'


class ShellWithoutAResolvableFolder(unittest.TestCase):
    """A real zsh whose folder can't be resolved, because only a real zsh shows what it puts in PWD
    then. zsh 5.9 sets PWD to `.`. Walking up from `.` with ${dir:h} would never reach /, which is
    why find_venv searches only absolute paths."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def venv(self, path: str) -> Path:
        return make_venv(self.root / path)

    def deleted_folder(self) -> Path:
        return self.root / "deleted"

    def unsearchable_parent(self) -> Path:
        if os.geteuid() == 0:
            self.skipTest("root can search any folder, so it can always resolve its own folder")
        parent = self.root / "parent"
        (parent / "child").mkdir(parents=True)
        # Runs before the temporary directory's cleanup, which can't delete inside the parent
        self.addCleanup(parent.chmod, 0o700)
        return parent

    def zsh(
        self, setup: str, folder: Path, script: str, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Run script in a zsh that setup starts in folder."""
        # Undo what the previous run's setup did to the folder, so each run starts the same way
        if setup == IN_A_DELETED_FOLDER:
            folder.mkdir(exist_ok=True)
        elif setup == UNDER_AN_UNSEARCHABLE_PARENT:
            folder.chmod(0o700)
        return run_or_fail_on_hang(
            self,
            ["/bin/sh", "-c", setup, "sh", str(folder), script],
            cwd=self.root,
            env={**BARE_ENV, **(env or {})},
        )

    def assert_folder_is_unresolved(self, setup: str, folder: Path) -> None:
        """Check the setup reproduces the condition, so a passing test can't come from a shell
        that resolved its folder after all."""
        result = self.zsh(setup, folder, 'print -r -- "${PWD}"')
        if result.stdout.strip().startswith("/"):
            self.skipTest(f"this zsh resolved its folder to {result.stdout.strip()!r}")

    def source_hooks(
        self, setup: str, folder: Path, then: str = "", env: dict[str, str] | None = None
    ) -> str:
        self.assert_folder_is_unresolved(setup, folder)
        script = (
            f"source '{UTILS}'\nsource '{HOOKS}'\n{then}"
            'print -r -- "PWD=${PWD} VIRTUAL_ENV=${VIRTUAL_ENV-<none>}'
            ' VIRTUAL_ENV_PROMPT=${VIRTUAL_ENV_PROMPT-<none>}"\n'
        )
        result = self.zsh(setup, folder, script, env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_a_shell_in_a_deleted_folder_finishes_starting_with_no_venv(self) -> None:
        self.assertEqual(
            self.source_hooks(IN_A_DELETED_FOLDER, self.deleted_folder()),
            "PWD=. VIRTUAL_ENV=<none> VIRTUAL_ENV_PROMPT=<none>",
        )

    def test_a_venv_inherited_by_a_shell_in_a_deleted_folder_is_unset(self) -> None:
        inherited = self.venv("project/.venv")
        self.assertEqual(
            self.source_hooks(
                IN_A_DELETED_FOLDER,
                self.deleted_folder(),
                env={"VIRTUAL_ENV": str(inherited), "VIRTUAL_ENV_PROMPT": "(project) "},
            ),
            "PWD=. VIRTUAL_ENV=<none> VIRTUAL_ENV_PROMPT=<none>",
        )

    def test_a_shell_in_a_deleted_folder_activates_a_venv_after_cd_into_its_project(
        self,
    ) -> None:
        venv = self.venv("project/.venv")
        self.assertEqual(
            self.source_hooks(
                IN_A_DELETED_FOLDER, self.deleted_folder(), then=f"cd '{self.root / 'project'}'\n"
            ),
            f"PWD={self.root / 'project'} VIRTUAL_ENV={venv} VIRTUAL_ENV_PROMPT=<none>",
        )

    def test_a_shell_under_an_unsearchable_parent_finishes_starting(self) -> None:
        self.assertEqual(
            self.source_hooks(UNDER_AN_UNSEARCHABLE_PARENT, self.unsearchable_parent()),
            "PWD=. VIRTUAL_ENV=<none> VIRTUAL_ENV_PROMPT=<none>",
        )

    def test_a_shell_under_an_unsearchable_parent_activates_no_venv_from_its_folder(
        self,
    ) -> None:
        # Activating ./.venv here wouldn't work, because VIRTUAL_ENV would name a path through the
        # parent the shell can't search
        parent = self.unsearchable_parent()
        self.venv("parent/child/.venv")
        self.assertEqual(
            self.source_hooks(UNDER_AN_UNSEARCHABLE_PARENT, parent),
            "PWD=. VIRTUAL_ENV=<none> VIRTUAL_ENV_PROMPT=<none>",
        )


class NoSubprocessOnStartupCdOrPrompt(unittest.TestCase):
    """Startup, every cd and every prompt run this code, so it must not fork: a command
    substitution or an external command adds a process start to each of them."""

    def test_starting_changing_folder_and_each_prompt_fork_nothing(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        make_venv(root / "project" / ".venv")
        deep = root / "project" / "src" / "module"
        deep.mkdir(parents=True)
        (root / "elsewhere").mkdir()
        script = (
            f"source '{UTILS}'\n{TRACE_PS4}ZSH_HIGHLIGHT_HIGHLIGHTERS=(main)\n"
            "setopt xtrace\n"
            # Startup, walking up two folders to the venv
            f"source '{HOOKS}'\n"
            # cd out of the project, which deactivates, and back in, which activates
            f"cd '{root / 'elsewhere'}'\n"
            f"cd '{deep}'\n"
            # A prompt with a relative PWD and one with an absolute PWD, and the venv search in a
            # folder zsh can't resolve
            "PWD=.\nfor hook in $precmd_functions; do $hook; done\nactivate_venv\n"
            f"PWD='{deep}'\nfor hook in $precmd_functions; do $hook; done\n"
            "unsetopt xtrace\n"
        )
        result = run_or_fail_on_hang(self, ["zsh", "-f", "-c", script], deep, BARE_ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        # The trace covers each part, so a run that traced nothing can't pass
        for traced in ("find_venv", "activate_venv", HIGHLIGHT_HOOK, "source"):
            self.assertIn(traced, result.stderr)
        forked = [line for line in result.stderr.splitlines() if re.search(r"\+<[1-9]", line)]
        self.assertEqual(forked, [])


if __name__ == "__main__":
    unittest.main()
