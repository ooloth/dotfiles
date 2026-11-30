#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Tests for tools/orca/update.bash, which installs the skills Orca ships for driving Orca and turns
on Orca's agent status hooks.

Run with: uv run tools/orca/tests/test_update.py

Each test builds a throwaway HOME holding the repo at ~/Repos/ooloth/dotfiles, the install path in
utils.bash, and runs the script under macOS's own bash. An `orca` stub on PATH records the
arguments of every call. For `skills install` it prints the JSON summary the test sets and exits
with the status the test sets, and for `agent hooks status` it prints the hook states the test
sets, the way the real commands do with --json. A `codex` stub stands in for Codex being installed.
No test reaches the real Orca, writes into the real skills folder or changes the real hooks.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
SKILLS = ("orca-cli", "orchestration")
INSTALL = "skills install --skill orca-cli --skill orchestration --agent universal --force --json"
HOOKS_ON = "agent hooks on --json"
HOOKS_STATUS = "agent hooks status --json"

ORCA_STUB = """#!/bin/bash
echo "$*" >> "${ORCA_LOG}"
case "$1 $2" in
  "skills install")
    printf '%s\\n' "${FAKE_ORCA_JSON}"
    exit "${FAKE_ORCA_STATUS:-0}"
    ;;
  "agent hooks")
    [[ "$3" == status ]] && printf '%s\\n' "${FAKE_HOOKS_JSON}"
    exit 0
    ;;
esac
echo "unexpected orca call: $*" >&2
exit 2
"""

CODEX_STUB = """#!/bin/bash
exit 0
"""


def summary(left_alone: int = 0) -> str:
    """The parts of `orca skills install --json` output the script reads: a line per skill, and
    the number of copies the installer left alone, such as one in a folder it can't write to."""
    reason = "Orca can't write to this folder"
    return json.dumps(
        {
            "summary": {
                "ok": True,
                "leftAloneCount": left_alone,
                "skills": [
                    {"name": "orca-cli", "line": f"No change · 1 skipped: {reason}"}
                    if left_alone
                    else {"name": "orca-cli", "line": "Installed"},
                    {"name": "orchestration", "line": "No change"},
                ],
            }
        }
    )


def hook_states(claude: str = "installed", codex: str = "installed") -> str:
    """The parts of `orca agent hooks status --json` output the script reads: each agent's state."""
    statuses = [
        {"agent": "claude", "state": claude},
        {"agent": "openclaude", "state": "not_installed"},
        {"agent": "codex", "state": codex},
    ]
    return json.dumps({"ok": True, "result": {"enabled": True, "statuses": statuses}})


def write_stubs(folder: Path, with_codex: bool) -> Path:
    """Write the `orca` stub, and the `codex` one when asked, into `folder`, then make the folder
    read-only, so tests that share it can't change what the others run."""
    folder.mkdir(parents=True)
    stubs = {"orca": ORCA_STUB, "codex": CODEX_STUB} if with_codex else {"orca": ORCA_STUB}
    for name, text in stubs.items():
        stub = folder / name
        stub.write_text(text)
        stub.chmod(0o755)
    folder.chmod(0o555)
    return folder


@dataclass(frozen=True)
class Run:
    status: int
    output: str
    orca: list[str]


class Machine:
    """A temporary HOME for the update script to run against, with `stubs` first on PATH."""

    def __init__(self, root: Path, stubs: Path, install_is_this_checkout: bool = True) -> None:
        root = root.resolve()
        self.home = root / "home"
        dotfiles = self.home / "Repos" / "ooloth" / "dotfiles"
        dotfiles.parent.mkdir(parents=True)
        if install_is_this_checkout:
            dotfiles.symlink_to(REPO)
        else:
            dotfiles.mkdir()  # the install is another checkout, as when run from a worktree
        self.stubs = stubs
        self.orca_log = root / "orca.log"

    def run(
        self,
        computer: str = "air",
        orca_status: int = 0,
        orca_json: str = summary(),
        hooks_json: str = hook_states(),
    ) -> Run:
        self.orca_log.write_text("")
        result = subprocess.run(
            ["/bin/bash", str(REPO / "tools" / "orca" / "update.bash")],
            env={
                "HOME": str(self.home),
                "PATH": f"{self.stubs}:/usr/bin:/bin",
                "COMPUTER": computer,
                "ORCA_LOG": str(self.orca_log),
                "FAKE_ORCA_STATUS": str(orca_status),
                "FAKE_ORCA_JSON": orca_json,
                "FAKE_HOOKS_JSON": hooks_json,
            },
            capture_output=True,
            text=True,
            check=False,
        )
        calls = [line for line in self.orca_log.read_text().splitlines() if line]
        return Run(result.returncode, result.stdout + result.stderr, calls)


class UpdateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._stubs_tmp = tempfile.TemporaryDirectory()
        root = Path(cls._stubs_tmp.name)
        cls.stubs = write_stubs(root / "with-codex", with_codex=True)
        cls.stubs_without_codex = write_stubs(root / "without-codex", with_codex=False)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._stubs_tmp.cleanup()  # resets the read-only folders' permissions first

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self.tmp.name), self.stubs)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_installs_the_skills_and_turns_the_hooks_on_on_every_machine(self) -> None:
        for computer in ("air", "mini", "work"):
            with self.subTest(computer=computer):
                run = self.machine.run(computer=computer)
                self.assertEqual(run.status, 0, run.output)
                self.assertEqual(run.orca, [INSTALL, HOOKS_ON, HOOKS_STATUS])
                self.assertIn("orca-cli: Installed", run.output)
                self.assertIn("orchestration: No change", run.output)

    def test_fails_when_the_install_fails(self) -> None:
        run = self.machine.run(orca_status=1)
        self.assertNotEqual(run.status, 0, run.output)
        self.assertEqual(run.orca, [INSTALL])

    def test_fails_naming_the_reason_when_the_installer_leaves_a_copy_alone(self) -> None:
        run = self.machine.run(orca_json=summary(left_alone=1))
        self.assertNotEqual(run.status, 0, run.output)
        self.assertIn(
            "orca-cli: No change · 1 skipped: Orca can't write to this folder", run.output
        )

    def test_fails_with_its_own_message_when_the_installer_prints_no_summary(self) -> None:
        run = self.machine.run(orca_status=1, orca_json="orca: something went wrong")
        self.assertNotEqual(run.status, 0, run.output)
        self.assertIn("Orca's skill install failed", run.output)

    def test_fails_naming_claude_when_its_hooks_are_not_installed(self) -> None:
        run = self.machine.run(hooks_json=hook_states(claude="not_installed"))
        self.assertNotEqual(run.status, 0, run.output)
        self.assertIn("claude", run.output)

    def test_fails_naming_codex_when_codex_is_installed_without_its_hooks(self) -> None:
        run = self.machine.run(hooks_json=hook_states(codex="not_installed"))
        self.assertNotEqual(run.status, 0, run.output)
        self.assertIn("codex", run.output)

    def test_needs_no_codex_hooks_on_a_mac_without_codex(self) -> None:
        machine = Machine(Path(self.tmp.name) / "no-codex", self.stubs_without_codex)
        run = machine.run(hooks_json=hook_states(codex="not_installed"))
        self.assertEqual(run.status, 0, run.output)

    def test_does_nothing_when_run_from_a_checkout_other_than_the_install(self) -> None:
        # ~/.agents/skills and the hook files lead into the install, so a worktree's run would
        # write there
        machine = Machine(Path(self.tmp.name) / "worktree", self.stubs, False)
        run = machine.run()
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.orca, [])
        self.assertIn("Skipping", run.output)


class IgnoreTest(unittest.TestCase):
    def test_git_ignores_each_installed_skill(self) -> None:
        for skill in SKILLS:
            with self.subTest(skill=skill):
                path = f"tools/agents/config/skills/{skill}/SKILL.md"
                result = subprocess.run(
                    ["git", "-C", str(REPO), "check-ignore", "--quiet", "--no-index", path],
                    check=False,
                )
                self.assertEqual(result.returncode, 0, f"{path} is not ignored")


if __name__ == "__main__":
    unittest.main()
