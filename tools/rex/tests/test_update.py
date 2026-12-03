#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Tests for tools/rex/update.bash, which links Rex's config and checks that the skill
and hooks `rex skill setup` installed into each agent still match the installed Rex.

Run with: uv run tools/rex/tests/test_update.py

Each test runs the script under macOS's own bash with a throwaway HOME. Without a dotfiles install
in that HOME, the link step skips itself; the link test gives HOME one that resolves to this
checkout. A `rex` stub prints the `rex skill status --json` report the test sets and exits with
the status it sets. It is reached either on PATH, as inside a Rex pane, or at the CLI path in
Rex's Application Support folder, as anywhere else. No test reaches the real Rex.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
SCRIPT = REPO / "tools" / "rex" / "update.bash"
JQ_DIR = Path(shutil.which("jq") or "/usr/bin/jq").parent

# Where Rex keeps itself under HOME, and where its CLI sits inside that folder
REX_SUPPORT = Path("Library/Application Support/com.superlogical.rex")
REX_CLI = REX_SUPPORT / "RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"

REX_STUB = """#!/bin/bash
[[ "$*" == "skill status --json" ]] || { echo "unexpected rex call: $*" >&2; exit 2; }
printf '%s\\n' "${FAKE_REX_STATUS}"
exit "${FAKE_REX_EXIT:-0}"
"""


def report(
    claude_skill: str = "current", codex_hook: str = "current", opencode_detected: bool = False
) -> str:
    """The parts of `rex skill status --json` the script reads: each agent, whether Rex found it,
    and the state of each item Rex installed for it. Rex reports `unsupported` for a hook an agent
    can't run, as it does for pi, which it finds on this machine."""
    return json.dumps(
        {
            "scope": "user",
            "harnesses": [
                {
                    "id": "claude",
                    "detected": True,
                    "items": [
                        {
                            "kind": "skill",
                            "path": "/home/alice/.claude/skills/rex",
                            "state": claude_skill,
                        },
                        {
                            "kind": "hook",
                            "path": "/home/alice/.claude/settings.json",
                            "state": "current",
                        },
                    ],
                },
                {
                    "id": "codex",
                    "detected": True,
                    "items": [
                        {
                            "kind": "hook",
                            "path": "/home/alice/.codex/hooks.json",
                            "state": codex_hook,
                        }
                    ],
                },
                {
                    "id": "pi",
                    "detected": True,
                    "items": [
                        {
                            "kind": "skill",
                            "path": "/home/alice/.pi/agent/skills/rex",
                            "state": "current",
                        },
                        {"kind": "hook", "path": "", "state": "unsupported"},
                    ],
                },
                {
                    "id": "opencode",
                    "detected": opencode_detected,
                    "items": [
                        {
                            "kind": "skill",
                            "path": "/home/alice/.agents/skills/rex",
                            "state": "outdated",
                        },
                        {"kind": "hook", "path": "", "state": "unsupported"},
                    ],
                },
            ],
        }
    )


class UpdateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        cls.with_rex = root / "with-rex"
        cls.without_rex = root / "without-rex"
        for folder, stubs in (
            (cls.with_rex, {"rex": REX_STUB}),
            (cls.without_rex, {}),
        ):
            folder.mkdir()
            for name, text in stubs.items():
                (folder / name).write_text(text)
                (folder / name).chmod(0o755)
            folder.chmod(0o555)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def run_update(
        self,
        status: str = report(),
        exit_code: int = 0,
        rex_on_path: bool = True,
        home_setup: list[str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Runs the script. `home_setup` names what HOME holds: "rex-folder" for Rex's
        Application Support folder, "rex-cli" for the CLI inside it, and "install" for a dotfiles
        install that resolves to this checkout."""
        stubs = self.with_rex if rex_on_path else self.without_rex
        with tempfile.TemporaryDirectory() as home:
            for part in home_setup or []:
                if part == "rex-folder":
                    (Path(home) / REX_SUPPORT).mkdir(parents=True)
                elif part == "rex-cli":
                    (Path(home) / REX_CLI).parent.mkdir(parents=True)
                    (Path(home) / REX_CLI).symlink_to(self.with_rex / "rex")
                elif part == "install":
                    (Path(home) / "Repos/ooloth").mkdir(parents=True)
                    (Path(home) / "Repos/ooloth/dotfiles").symlink_to(REPO)
            run = subprocess.run(
                ["/bin/bash", str(SCRIPT)],
                env={
                    "HOME": home,
                    "PATH": f"{stubs}:{JQ_DIR}:/usr/bin:/bin",
                    "FAKE_REX_STATUS": status,
                    "FAKE_REX_EXIT": str(exit_code),
                },
                capture_output=True,
                text=True,
                check=False,
            )
            self.linked = (Path(home) / ".config/rex/init.lua").resolve()
            return run

    def test_passes_when_every_detected_agent_is_current_or_unsupported(self) -> None:
        run = self.run_update()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("current for claude, codex, pi", run.stdout)

    def test_fails_naming_the_agent_and_item_and_the_fix_when_one_is_out_of_date(self) -> None:
        run = self.run_update(report(claude_skill="outdated"))
        output = run.stdout + run.stderr
        self.assertNotEqual(run.returncode, 0, output)
        self.assertIn("claude skill /home/alice/.claude/skills/rex: outdated", output)
        self.assertIn("rex skill setup", output)

    def test_fails_on_any_state_it_does_not_know(self) -> None:
        run = self.run_update(report(codex_hook="missing"))
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("codex hook /home/alice/.codex/hooks.json: missing", run.stdout + run.stderr)

    def test_ignores_an_agent_rex_did_not_find_on_this_machine(self) -> None:
        run = self.run_update(report(opencode_detected=False))
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_checks_an_agent_once_rex_finds_it(self) -> None:
        run = self.run_update(report(opencode_detected=True))
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("opencode skill", run.stdout + run.stderr)

    def test_fails_when_rex_cannot_report(self) -> None:
        run = self.run_update("Error: server not running", exit_code=1)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("rex skill status", run.stdout + run.stderr)

    def test_fails_on_a_report_it_cannot_read(self) -> None:
        run = self.run_update("not json")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("can't read", run.stdout + run.stderr)

    def test_fails_on_a_report_it_cannot_classify(self) -> None:
        cases = {
            "lists no agents": json.dumps({"harnesses": []}),
            "without saying whether Rex found it": json.dumps(
                {"harnesses": [{"id": "claude", "found": True, "items": []}]}
            ),
            "found no agent": json.dumps(
                {"harnesses": [{"id": "claude", "detected": False, "items": []}]}
            ),
        }
        for reason, status in cases.items():
            with self.subTest(reason=reason):
                run = self.run_update(status)
                self.assertNotEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertIn(reason, run.stdout + run.stderr)

    def test_checks_rex_outside_a_rex_pane_through_its_own_folder(self) -> None:
        run = self.run_update(
            report(claude_skill="outdated"), rex_on_path=False, home_setup=["rex-cli"]
        )
        self.assertNotEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("claude skill /home/alice/.claude/skills/rex: outdated", run.stderr)

    def test_fails_naming_the_path_when_rex_is_installed_but_its_cli_is_not_found(self) -> None:
        run = self.run_update(rex_on_path=False, home_setup=["rex-folder"])
        self.assertNotEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("Contents/MacOS/rex", run.stdout + run.stderr)

    def test_skips_the_check_where_rex_is_not_installed(self) -> None:
        run = self.run_update(rex_on_path=False)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("Rex isn't installed", run.stdout + run.stderr)

    def test_links_rexs_config_from_the_install(self) -> None:
        run = self.run_update(home_setup=["install"])
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.linked, (REPO / "tools/rex/config/init.lua").resolve())


if __name__ == "__main__":
    unittest.main()
