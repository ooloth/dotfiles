#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Tests for find_venv in tools/zsh/config/hooks.zsh, which finds the nearest Python virtual
environment at or above PWD for activate_venv.

Run with: uv run tools/zsh/tests/test_venv_search.py

Each test sources the real file in a bare zsh, then sets PWD directly and calls find_venv, so it can
try values no folder has, such as a relative PWD, and never runs an activate script. Some run it for
every short PWD, and some trace the shell with xtrace to pin which folders it searches for an
absolute PWD without a venv having to exist under /.
"""

from __future__ import annotations

import itertools
import os
import re
import string
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hooks_fixtures import (  # noqa: E402  (from the folder inserted on the path above)
    BARE_ENV,
    EVERY_SHORT_PWD,
    HOOKS,
    TRACE_PS4,
    UTILS,
    as_text,
    make_venv,
    run_or_fail_on_hang,
)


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


def file_another_account_owns() -> Path:
    """A regular file that exists on every Mac and belongs to root, not to whoever runs the tests."""
    for candidate in ("/etc/zprofile", "/etc/profile", "/etc/hosts"):
        path = Path(candidate)
        if path.is_file() and path.stat().st_uid != os.geteuid():
            return path
    raise unittest.SkipTest("no file another account owns, as when the tests run as root")


class FindVenvSkipsAVenvAnotherAccountOwns(unittest.TestCase):
    """A folder above PWD, such as /Users/Shared, can be writable by other accounts, so a venv there
    may hold another account's activate script, which activating would run in this shell. Its
    activate script here is a link to a file root owns, which a test can make without root, and
    find_venv, like the source that would follow, goes by the file the link points to."""

    def test_a_venv_whose_activate_another_account_owns_is_passed_over_for_one_above(
        self,
    ) -> None:
        foreign = file_another_account_owns()
        for name in (".venv", "venv"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                own = make_venv(root / "project" / ".venv")
                planted = root / "project" / "shared" / name / "bin"
                planted.mkdir(parents=True)
                (planted / "activate").symlink_to(foreign)
                # PWD is set without a cd, so no activate script runs, not even in a failing run
                script = (
                    f"source '{UTILS}'\nsource '{HOOKS}'\n"
                    f"PWD='{root / 'project' / 'shared'}'\nfind_venv\n"
                    'print -r -- "${venv}"\n'
                )
                result = run_or_fail_on_hang(self, ["zsh", "-f", "-c", script], root, BARE_ENV)
                self.assertEqual((result.stdout.strip(), result.stderr), (str(own), ""))


# A check find_venv traces for a folder, for each of the two names a venv can have
TRACED_CHECK = re.compile(
    r"\+<\d+>\[\[ -f (?P<path>.+/(\.venv|venv))/bin/activate( && -O (?P=path)/bin/activate)? \]\]$"
)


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
                checked[pwd].append(match["path"])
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


if __name__ == "__main__":
    unittest.main()
