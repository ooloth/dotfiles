#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Tests for tools/zsh/config/hooks.zsh: activate_venv and find_venv, which activate the nearest
Python virtual environment when zsh starts and on every cd; pause_highlighting_on_relative_pwd, the
precmd hook that pauses syntax highlighting while zsh can't resolve its folder; the Python search
paths the shell leaves unset; and warn_secret_in_history, which keeps lines holding a literal secret
out of the history file.

Run with: uv run tools/zsh/tests/test_hooks.py

The venv tests build folders in a temporary directory, with fake activate scripts that set
VIRTUAL_ENV, then start a bare zsh in one of them, source the real file, and print VIRTUAL_ENV. A
few cd somewhere else afterwards, which runs the chpwd hook. Others start zsh in a folder it can't
resolve, a deleted one or one under a parent it can't search, and run find_venv for every short PWD.
Two trace the shell with xtrace: one pins the folders find_venv searches for an absolute PWD, and
one shows that startup, cd and each prompt start no other process. The highlighting tests run the
registered precmd hooks with PWD set directly, and one drives a real interactive zsh with
zsh-syntax-highlighting loaded on a pseudo-terminal, started in a deleted folder. The secret tests
run the registered zshaddhistory hooks on given lines, and one drives a real interactive zsh on a
pseudo-terminal to read the history file it writes.
"""

from __future__ import annotations

import itertools
import os
import re
import string
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
UTILS = REPO / "tools" / "zsh" / "utils.zsh"
HOOKS = REPO / "tools" / "zsh" / "config" / "hooks.zsh"
TOOLS = REPO / "tools" / "zsh" / "config" / "tools.zsh"


class ActivateVenv(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def venv(self, path: str) -> Path:
        venv = self.root / path
        (venv / "bin").mkdir(parents=True)
        (venv / "bin" / "activate").write_text(
            f'export VIRTUAL_ENV="{venv}"\ndeactivate() {{ unset -f deactivate; }}\n'
        )
        return venv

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
            env={
                "HOME": os.environ["HOME"],
                "PATH": "/usr/bin:/bin",
                "TERM": "dumb",
                "COMPUTER_NAME": "Air",
            },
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


# How long a bare zsh may take to source hooks.zsh before the test calls it hung. Sourcing takes
# milliseconds, so this only needs to outlast a busy machine.
SOURCING_TIMEOUT = 5

BARE_ENV = {
    "HOME": os.environ["HOME"],
    "PATH": "/usr/bin:/bin",
    "TERM": "dumb",
    "COMPUTER_NAME": "Air",
    "DOTFILES": str(REPO),
}

# Starts zsh in a folder that is deleted after the shell's parent enters it, as when a tmux server
# keeps a worktree's folder after the worktree is removed
IN_A_DELETED_FOLDER = 'cd "$1" && rmdir "$1" && exec zsh -f -c "$2"'

# Starts zsh in "$1/child" after taking search permission off "$1", so the shell can't resolve the
# path of its own folder but can still read the folder itself
UNDER_AN_UNSEARCHABLE_PARENT = 'cd "$1/child" && chmod 600 "$1" && exec zsh -f -c "$2"'


def as_text(output: str | bytes | None) -> str:
    if isinstance(output, bytes):
        return output.decode(errors="replace")
    return output or ""


def run_or_fail_on_hang(
    test: unittest.TestCase,
    argv: list[str],
    cwd: Path | str,
    env: dict[str, str],
    timeout: float = SOURCING_TIMEOUT,
) -> subprocess.CompletedProcess[str]:
    """Run argv, failing the test by name when it is still running after the timeout, because a
    hang is the failure these tests look for, and a timeout error would hide that."""
    try:
        return subprocess.run(
            argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired as hung:
        test.fail(
            f"zsh hung: still running {timeout} s after it started, with output"
            f" {as_text(hung.stdout)!r} and errors {as_text(hung.stderr)!r}"
        )


class ShellWithoutAResolvableFolder(unittest.TestCase):
    """A real zsh whose folder can't be resolved, because only a real zsh shows what it puts in PWD
        then. zsh 5.9 sets PWD to `.`. Walking up from `.` with ${dir:h} would never reach /, which is
    why find_venv searches only absolute paths."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def venv(self, path: str) -> Path:
        venv = self.root / path
        (venv / "bin").mkdir(parents=True)
        (venv / "bin" / "activate").write_text(
            f'export VIRTUAL_ENV="{venv}"\ndeactivate() {{ unset -f deactivate; }}\n'
        )
        return venv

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


# Every PWD of 0 to 6 characters from these, 5,461 in all: relative, the root, repeated slashes,
# dot segments and spaces
PWD_ALPHABET = ("/", "a", ".", " ")
EVERY_SHORT_PWD: list[str] = [
    "".join(characters)
    for length in range(7)
    for characters in itertools.product(PWD_ALPHABET, repeat=length)
]


class FindVenvEndsForEveryPwd(unittest.TestCase):
    """Runs find_venv once for each short PWD in one zsh. Each value is printed before its call,
    so a hang names the value that caused it."""

    def find_venv_for_every_pwd(self, start: Path) -> dict[str, str]:
        script = (
            f"source '{UTILS}'\nsource '{HOOKS}'\n"
            "print -r -- '<sourced>'\n"
            'for value in "$@"; do\n'
            "  print -rn -- \"${value}\"$'\\t'\n"
            '  PWD="${value}"\n'
            "  find_venv\n"
            '  print -r -- "${venv}"\n'
            "done\n"
        )
        try:
            result = subprocess.run(
                ["zsh", "-f", "-c", script, "zsh", *EVERY_SHORT_PWD],
                cwd=start,
                env=BARE_ENV,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except subprocess.TimeoutExpired as hung:
            output = as_text(hung.stdout)
            if "<sourced>\n" not in output:
                self.fail(f"zsh hung sourcing hooks.zsh in {start}, before any PWD was tried")
            last = output.rsplit("\n", 1)[-1].removesuffix("\t")
            self.fail(f"find_venv never returned for PWD {last!r}")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.split("\n")[:-1]
        self.assertEqual(lines[:1], ["<sourced>"], result.stderr)
        found = dict(line.split("\t", 1) for line in lines[1:])
        self.assertEqual(len(found), len(EVERY_SHORT_PWD))
        return found

    def relative_pwds_with_a_venv(self, found: dict[str, str]) -> dict[str, str]:
        # An absolute value probes the real filesystem from /, so only relative ones are checked
        return {pwd: venv for pwd, venv in found.items() if not pwd.startswith("/") and venv}

    def test_find_venv_returns_for_every_short_pwd(self) -> None:
        # A loop that walked a relative PWD would find ./.venv and return before cycling, so a
        # tree with no venv is what lets this test catch a walk that never ends
        with tempfile.TemporaryDirectory() as directory:
            start = Path(directory).resolve() / "plain"
            start.mkdir()
            found = self.find_venv_for_every_pwd(start)
        self.assertEqual(self.relative_pwds_with_a_venv(found), {})

    def test_no_relative_pwd_finds_a_venv_beside_or_below_the_folder(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            start = Path(directory).resolve()
            for venv in (start / ".venv", start / "a" / ".venv"):
                (venv / "bin").mkdir(parents=True)
                (venv / "bin" / "activate").write_text(f'export VIRTUAL_ENV="{venv}"\n')
            found = self.find_venv_for_every_pwd(start)
        self.assertEqual(self.relative_pwds_with_a_venv(found), {})


# zsh prints each command it runs to stderr under xtrace, prefixed with PS4. Putting ZSH_SUBSHELL in
# PS4 shows which commands ran in a forked process: a command substitution, a subshell, or an
# external command, each of which counts 1 or more where the shell itself counts 0.
TRACE_PS4 = "PS4='+<${ZSH_SUBSHELL}>'\nsetopt prompt_subst\n"
TRACED_CHECK = re.compile(r"\+<\d+>\[\[ -f (.+)/(\.venv|venv)/bin/activate \]\]$")


def letter_missing_at_root() -> str:
    """A one-letter folder name that doesn't exist under /, so searching it reads / and finds no
    venv there, and writes nothing."""
    for letter in string.ascii_lowercase:
        if not Path(f"/{letter}").exists():
            return letter
    raise unittest.SkipTest("every one-letter name exists under /")


class FindVenvSearchesEveryFolderAboveAnAbsolutePwd(unittest.TestCase):
    """Traces the [[ -f ]] checks find_venv makes, so the folders it searches for an absolute PWD
    are pinned without a venv having to exist under /."""

    def setUp(self) -> None:
        if Path("/.venv").exists() or Path("/venv").exists():
            self.skipTest("a venv under / would end every search there, before the folders checked")
        self.letter = letter_missing_at_root()

    def searches(self, pwds: list[str]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
        """Return the paths find_venv checked for each PWD, and the folders reference_search
        visits for it. reference_search walks up with ${dir:h} and stops at / or an empty path,
        the condition every absolute PWD must still be searched by."""
        script = (
            f"source '{UTILS}'\nsource '{HOOKS}'\n{TRACE_PS4}"
            "reference_search() {\n"
            '  local dir="${PWD}"\n'
            '  while [[ "${dir}" != "/" && -n "${dir}" ]]; do\n'
            '    print -u2 -r -- "<reference>${dir}"\n'
            '    dir="${dir:h}"\n'
            "  done\n"
            "}\n"
            'for value in "$@"; do\n'
            '  print -u2 -r -- "<pwd>${value}"\n'
            '  PWD="${value}"\n'
            "  reference_search\n"
            "  setopt xtrace\n"
            "  find_venv\n"
            "  unsetopt xtrace\n"
            "done\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            result = run_or_fail_on_hang(
                self, ["zsh", "-f", "-c", script, "zsh", *pwds], directory, BARE_ENV
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        checked: dict[str, list[str]] = {}
        reference: dict[str, list[str]] = {}
        pwd = ""
        for line in result.stderr.splitlines():
            if line.startswith("<pwd>"):
                pwd = line.removeprefix("<pwd>")
                checked[pwd], reference[pwd] = [], []
            elif line.startswith("<reference>"):
                reference[pwd].append(line.removeprefix("<reference>"))
            elif match := TRACED_CHECK.match(line):
                checked[pwd].append(f"{match[1]}/{match[2]}")
        self.assertEqual(list(checked), pwds)
        return checked, reference

    def test_every_folder_above_an_absolute_pwd_is_searched_except_the_root_spelled_slash(
        self,
    ) -> None:
        # The root is never searched as /, but // is, as the reference condition does: ${dir:h}
        # of //a is //, and only / ends the walk
        top = f"/{self.letter}"
        expected_folders = {
            top: [top],
            f"{top}/b": [f"{top}/b", top],
            f"/{top}": [f"/{top}", "//"],
            f"{top}/./b": [f"{top}/./b", f"{top}/.", top],
            f"{top}/": [f"{top}/"],
        }
        checked, _ = self.searches(list(expected_folders))
        self.assertEqual(
            checked,
            {
                pwd: [path for folder in folders for path in (f"{folder}/.venv", f"{folder}/venv")]
                for pwd, folders in expected_folders.items()
            },
        )

    def test_every_short_absolute_pwd_searches_the_folders_the_reference_condition_visits(
        self,
    ) -> None:
        # Every absolute PWD of 1 to 6 characters from /, a missing one-letter name and .
        pwds = [
            "/" + "".join(rest)
            for length in range(6)
            for rest in itertools.product(("/", self.letter, "."), repeat=length)
        ]
        checked, reference = self.searches(pwds)
        self.assertEqual(
            checked,
            {
                pwd: [path for folder in folders for path in (f"{folder}/.venv", f"{folder}/venv")]
                for pwd, folders in reference.items()
            },
        )


# The precmd hook hooks.zsh adds so zsh-syntax-highlighting never runs its own walk up from a
# relative PWD, which never ends
HIGHLIGHT_HOOK = "pause_highlighting_on_relative_pwd"


class NoSubprocessOnStartupCdOrPrompt(unittest.TestCase):
    """Startup, every cd and every prompt run this code, so it must not fork: a command
    substitution or an external command adds a process start to each of them."""

    def test_starting_changing_folder_and_each_prompt_fork_nothing(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        venv = root / "project" / ".venv"
        (venv / "bin").mkdir(parents=True)
        (venv / "bin" / "activate").write_text(
            f'export VIRTUAL_ENV="{venv}"\ndeactivate() {{ unset -f deactivate; }}\n'
        )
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


class HighlightingPausesWhilePwdIsRelative(unittest.TestCase):
    """Runs the registered precmd hooks, as zsh does before each prompt, with PWD set directly, so
    it needs neither the plugin nor a deleted folder."""

    def precmd_states(
        self, before: str, steps: list[str], after: str = ""
    ) -> subprocess.CompletedProcess[str]:
        script = f"source '{UTILS}'\n{before}source '{HOOKS}'\n{after}"
        script += (
            f"(( ${{precmd_functions[(Ie){HIGHLIGHT_HOOK}]}} ))"
            " && print registered || print not-registered\n"
        )
        for pwd in steps:
            script += f"PWD='{pwd}'\nfor hook in $precmd_functions; do $hook; done\n"
            script += 'print -r -- "${PWD}: [${(j:,:)ZSH_HIGHLIGHT_HIGHLIGHTERS}]"\n'
        with tempfile.TemporaryDirectory() as directory:
            return run_or_fail_on_hang(self, ["zsh", "-f", "-c", script], directory, BARE_ENV)

    def test_highlighters_are_emptied_on_a_relative_pwd_and_restored_on_an_absolute_one(
        self,
    ) -> None:
        # Two relative prompts in a row, so a hook that saved the list on every pause would save
        # the empty one and never restore the original
        result = self.precmd_states(
            "ZSH_HIGHLIGHT_HIGHLIGHTERS=(main brackets)\n", [".", ".", "/", ".", "/"]
        )
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "registered",
                ".: []",
                ".: []",
                "/: [main,brackets]",
                ".: []",
                "/: [main,brackets]",
            ],
            result.stderr,
        )

    def test_highlighters_set_after_startup_survive_prompts_and_come_back_after_a_pause(
        self,
    ) -> None:
        # A tool's shell.zsh sourced after hooks.zsh, or a command typed at the prompt, can change
        # the list, and the hook keeps that change rather than the list it saw at startup
        result = self.precmd_states(
            "ZSH_HIGHLIGHT_HIGHLIGHTERS=(main)\n",
            ["/", "/", ".", ".", "/", "/"],
            after="ZSH_HIGHLIGHT_HIGHLIGHTERS=(main brackets pattern)\n",
        )
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "registered",
                "/: [main,brackets,pattern]",
                "/: [main,brackets,pattern]",
                ".: []",
                ".: []",
                "/: [main,brackets,pattern]",
                "/: [main,brackets,pattern]",
            ],
            result.stderr,
        )

    def test_the_hook_runs_cleanly_in_a_shell_without_the_plugin(self) -> None:
        result = self.precmd_states("", [".", "/"])
        self.assertEqual(
            (result.returncode, result.stdout.splitlines(), result.stderr),
            (0, ["registered", ".: []", "/: []"], ""),
        )

    def test_highlighting_is_paused_for_every_relative_pwd_not_only_dot(self) -> None:
        # zsh 5.9 sets PWD to ., but another version may set another relative value. The short
        # values mix relative and absolute ones, so pauses and restores follow one another many
        # times.
        result = self.precmd_states("ZSH_HIGHLIGHT_HIGHLIGHTERS=(main)\n", EVERY_SHORT_PWD)
        expected = [f"{pwd}: [{'main' if pwd.startswith('/') else ''}]" for pwd in EVERY_SHORT_PWD]
        self.assertEqual(result.stdout.split("\n")[1:-1], expected, result.stderr)


PLUGIN = Path("/opt/homebrew/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh")
# core.zsh loads this one first. Both wrap the line editor's widgets, so the test loads it too where
# it is installed.
AUTOSUGGESTIONS = Path("/opt/homebrew/share/zsh-autosuggestions/zsh-autosuggestions.zsh")


class TypingInADeletedFolder(unittest.TestCase):
    """Drives a real interactive zsh with zsh-syntax-highlighting loaded on a pseudo-terminal,
    because the plugin's hang happens only while the line editor redraws a typed buffer."""

    def test_typed_commands_run_and_highlighting_returns_after_cd(self) -> None:
        import pty
        import select
        import time

        if not PLUGIN.exists():
            self.skipTest(
                f"zsh-syntax-highlighting isn't installed at {PLUGIN}, where core.zsh loads it"
                " from, as on CI, which doesn't install it"
            )

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        deleted = root / "deleted"
        deleted.mkdir()
        existing = root / "existing"
        existing.mkdir()
        # In the order the real .zshrc loads them: core.zsh loads both plugins before hooks.zsh
        autosuggestions = f"source '{AUTOSUGGESTIONS}'\n" if AUTOSUGGESTIONS.exists() else ""
        (root / ".zshrc").write_text(
            f"source '{UTILS}'\n{autosuggestions}source '{PLUGIN}'\nsource '{HOOKS}'\nPS1='> '\n"
        )

        leader, follower = pty.openpty()
        shell = subprocess.Popen(
            ["/bin/sh", "-c", 'cd "$1" && rmdir "$1" && exec zsh -i', "sh", str(deleted)],
            stdin=follower,
            stdout=follower,
            stderr=follower,
            env={**BARE_ENV, "ZDOTDIR": str(root), "TERM": "xterm-256color"},
            cwd=root,
        )
        os.close(follower)
        self.addCleanup(os.close, leader)
        self.addCleanup(shell.wait, 5)
        self.addCleanup(shell.kill)

        screen = bytearray()

        def wait_for(expected: bytes, since: int, seconds: float = 5) -> bool:
            deadline = time.monotonic() + seconds
            while expected not in screen[since:]:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                ready, _, _ = select.select([leader], [], [], min(remaining, 0.05))
                if ready:
                    try:
                        screen.extend(os.read(leader, 4096))
                    except OSError:
                        return False
            return True

        def keep_reading(seconds: float) -> None:
            deadline = time.monotonic() + seconds
            while (remaining := deadline - time.monotonic()) > 0:
                ready, _, _ = select.select([leader], [], [], min(remaining, 0.05))
                if ready:
                    try:
                        screen.extend(os.read(leader, 4096))
                    except OSError:
                        return

        def type_keys(keys: str) -> int:
            mark = len(screen)
            os.write(leader, keys.encode())
            return mark

        self.assertTrue(
            wait_for(b"> ", 0), f"no prompt after starting in a deleted folder: {bytes(screen)!r}"
        )

        # An unknown word is what reaches the plugin's path check, which walks up from PWD
        mark = type_keys("nosuchcommandxyz")
        # The highlighter skips a redraw while more keys are waiting, so the next keys wait until
        # the word is drawn and then a little longer: with zsh-autosuggestions loaded the word
        # appears before the highlighter checks it. A frozen editor never runs the next command,
        # and the next assertion catches it.
        wait_for(b"nosuchcommandxyz", mark, seconds=1)
        keep_reading(0.5)
        mark = type_keys("\nprint RAN-$((6*7))\n")
        self.assertTrue(
            wait_for(b"RAN-42", mark),
            f"a command typed after an unknown word never ran: {bytes(screen[mark:])!r}",
        )

        mark = type_keys(f"cd '{existing}'\n")
        self.assertTrue(wait_for(b"> ", mark), f"no prompt after cd: {bytes(screen[mark:])!r}")
        # The plugin draws a builtin such as print in green
        mark = type_keys("print")
        self.assertTrue(
            wait_for(b"\x1b[32m", mark),
            f"typing print after cd to an existing folder wasn't highlighted:"
            f" {bytes(screen[mark:])!r}",
        )
        type_keys("\x15exit\n")


class PythonSearchPaths(unittest.TestCase):
    # Every Python process started from the shell reads PYTHONPATH, so a project folder exported
    # there could shadow the modules of programs that have nothing to do with the project
    def test_a_python_project_gets_no_pythonpath_or_mypypath(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        home = root / "home"
        home.mkdir()
        project = root / "project"
        project.mkdir()
        (project / "pyproject.toml").write_text("")

        # tools.zsh also sources every tool's shell.zsh, so a variable any of them sets shows here
        script = (
            f"source '{UTILS}'\nsource '{TOOLS}'\nsource '{HOOKS}'\n"
            f"cd /\ncd '{project}'\n"
            'print -r -- "${PYTHONPATH-<none>} ${MYPYPATH-<none>}"\n'
        )
        result = subprocess.run(
            ["zsh", "-f", "-c", script],
            cwd=project,
            env={
                "HOME": str(home),
                "PATH": "/usr/bin:/bin",
                "TERM": "dumb",
                # tools/macos/shell.zsh reads the machine from this, and from scutil when unset
                "COMPUTER_NAME": "Air",
                "DOTFILES": str(REPO),
            },
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        self.assertEqual(result.stdout.strip(), "<none> <none>")


# Every way a secret was seen or could plausibly be typed after each marker. Flags take `=` or a run
# of spaces or tabs, a header takes a space, and an assignment takes `=`, with or without `export`.
FLAG_MARKERS = (
    "--api-key",
    "--password",
    "--token",
    "--access-token",
    "--client-secret",
    "--db-password",
)
FLAG_SEPARATORS = (" ", "  ", "\t", "=")
ASSIGNMENTS = ("JIRA_API_TOKEN", "EGNYTE_CLIENT_SECRET", "AWS_SECRET_ACCESS_KEY", "DB_PASSWORD")
QUOTES = (("", ""), ('"', '"'), ("'", "'"))
LITERAL_QUOTES = (*QUOTES, ("$'", "'"))
LITERALS = ("abc123", "ATATT3xFf-Zx_9")
REFERENCES = ("$TOKEN", "${TOKEN}", "$(secret get codefresh)")


def secret_lines(values: tuple[str, ...], quotes: tuple[tuple[str, str], ...]) -> list[str]:
    lines = []
    for opening, closing in quotes:
        for value in values:
            quoted = f"{opening}{value}{closing}"
            for marker in FLAG_MARKERS:
                for separator in FLAG_SEPARATORS:
                    lines.append(f"tool {marker}{separator}{quoted} --verbose")
            for bearer in ("Bearer", "bearer"):
                lines.append(f'curl -H "Authorization: {bearer} {value}" https://example.com')
            for name in ASSIGNMENTS:
                lines.append(f"{name}={quoted}")
                lines.append(f"export {name}={quoted}")
    return lines


def history_verdicts(lines: list[str], timeout: float = 30) -> list[tuple[int, str]]:
    """Run the registered zshaddhistory hooks on each line, as zsh does, and return each line's
    status and what the hooks printed to stderr."""
    script = (
        f"source '{UTILS}'\nsource '{HOOKS}'\n"
        'for line in "$@"; do\n'
        "  err=$({ for hook in $zshaddhistory_functions; do $hook \"$line\"$'\\n'"
        ' || { print -r -- "<status:$?>"; break; }; done } 2>&1)\n'
        '  print -r -- "${err:-<status:0>}"\n'
        "  print -r -- '<end>'\n"
        "done\n"
    )
    result = subprocess.run(
        ["zsh", "-f", "-c", script, "zsh", *lines],
        env={"HOME": tempfile.gettempdir(), "PATH": "/usr/bin:/bin", "TERM": "dumb"},
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    )
    verdicts = []
    for block in result.stdout.split("<end>\n")[:-1]:
        status = int(block.rsplit("<status:", 1)[1].split(">", 1)[0])
        verdicts.append((status, block.rsplit("<status:", 1)[0].strip()))
    return verdicts


class SecretsStayOutOfHistory(unittest.TestCase):
    def test_a_literal_after_any_marker_is_held_back_with_the_safe_way_named(self) -> None:
        lines = secret_lines(LITERALS, LITERAL_QUOTES)
        for line, (status, warning) in zip(lines, history_verdicts(lines), strict=True):
            with self.subTest(line=line):
                # 2 keeps the line for up-arrow in this shell but out of the history file
                self.assertEqual(status, 2)
                self.assertIn("secret add", warning)
                self.assertIn("secret get", warning)
                self.assertIn("standard input", warning)

    def test_a_reference_after_any_marker_is_saved_without_a_warning(self) -> None:
        lines = secret_lines(REFERENCES, QUOTES)
        for line, (status, warning) in zip(lines, history_verdicts(lines), strict=True):
            with self.subTest(line=line):
                self.assertEqual((status, warning), (0, ""))

    def test_lines_without_a_marker_are_saved_without_a_warning(self) -> None:
        lines = [
            "git status",
            "kubectl get pods -n example -o wide",
            "tool --password-file=secrets.txt",
            "tool --api-key-file ~/keys/example",
            "echo TOKEN=abc",
            "ls ~/.ssh",
            "tool --monkey abc",
        ]
        self.assertEqual(history_verdicts(lines), [(0, "")] * len(lines))

    def test_a_path_after_a_marker_is_saved_without_a_warning(self) -> None:
        lines = [
            "SSH_KEY=~/.ssh/id_ed25519",
            "export GOOGLE_KEY=/etc/example/key.json",
            "tool --ssh-key ~/.ssh/id_ed25519",
            "tool --client-key=./certs/client.key",
        ]
        self.assertEqual(history_verdicts(lines), [(0, "")] * len(lines))

    def test_a_long_pasted_line_is_checked_without_holding_up_the_prompt(self) -> None:
        # Runs of capitals and underscores are what a name the hook looks for is made of, so they
        # are among the slowest lines to rule out: a pattern that tried every start position took
        # 27 s on half this length.
        # Lowercase letters and hyphens are what a flag is made of, and letters what Bearer is.
        lines: list[str] = [
            "A_" * 20_000,
            "A_" * 20_000 + "_TOKEN=abc123",
            "-" * 40_000,
            "--a" * 13_000,
            "a" * 40_000,
            "--a" * 13_000 + "-token abc123",
        ]

        verdicts = history_verdicts(lines, timeout=5)

        self.assertEqual([status for status, _ in verdicts], [0, 2, 0, 0, 0, 2])


class SecretsStayOutOfTheHistoryFile(unittest.TestCase):
    """Runs a real interactive zsh on a pseudo-terminal, because zsh records history only for lines
    it reads interactively, and only that shows the hook's status keeps a line out of the file."""

    def test_the_file_keeps_references_and_drops_literals(self) -> None:
        import pty
        import select
        import time

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        history = root / "history"
        (root / ".zshrc").write_text(
            f"source '{UTILS}'\nsource '{HOOKS}'\n"
            f"HISTFILE='{history}'\nSAVEHIST=100\nHISTSIZE=100\nPS1='> '\n"
        )
        lines = [
            "echo kept",
            "true --api-key abc123",
            'true --api-key "$(true)"',
            "export EXAMPLE_TOKEN=abc123",
            "exit",
        ]

        leader, follower = pty.openpty()
        shell = subprocess.Popen(
            ["zsh", "-i"],
            stdin=follower,
            stdout=follower,
            stderr=follower,
            env={"HOME": str(root), "ZDOTDIR": str(root), "PATH": "/usr/bin:/bin", "TERM": "dumb"},
            cwd=root,
        )
        os.close(follower)
        self.addCleanup(os.close, leader)

        def drain(seconds: float) -> None:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                ready, _, _ = select.select([leader], [], [], 0.05)
                if ready:
                    try:
                        os.read(leader, 4096)
                    except OSError:
                        return

        drain(1.0)
        for line in lines:
            os.write(leader, f"{line}\n".encode())
            drain(0.3)
        shell.wait(timeout=10)

        self.assertEqual(
            history.read_text().splitlines(), ["echo kept", 'true --api-key "$(true)"', "exit"]
        )


if __name__ == "__main__":
    unittest.main()
