#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Tests for tools/rex/update.bash, which installs what Rex's tests need and checks that the skill
and hooks `rex skill setup` installed into each agent still match the installed Rex.

Run with: uv run tools/rex/tests/test_update.py

Each test runs the script under macOS's own bash with a throwaway HOME. A `brew` stub stands in for
Homebrew, and a `rex` stub prints the `rex skill status --json` report the test sets and exits with
the status it sets. No test reaches the real Rex or Homebrew.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
SCRIPT = REPO / "tools" / "rex" / "update.bash"

REX_STUB = """#!/bin/bash
[[ "$*" == "skill status --json" ]] || { echo "unexpected rex call: $*" >&2; exit 2; }
printf '%s\\n' "${FAKE_REX_STATUS}"
exit "${FAKE_REX_EXIT:-0}"
"""

BREW_STUB = """#!/bin/bash
exit 0
"""


def report(
    claude_skill: str = "current", codex_hook: str = "current", opencode_detected: bool = False
) -> str:
    """The parts of `rex skill status --json` the script reads: each agent, whether Rex found it,
    and the state of each item Rex installed for it. Rex reports `unsupported` for a hook an agent
    can't run."""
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
            (cls.with_rex, {"rex": REX_STUB, "brew": BREW_STUB}),
            (cls.without_rex, {"brew": BREW_STUB}),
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
        self, status: str = report(), exit_code: int = 0, stubs: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as home:
            return subprocess.run(
                ["/bin/bash", str(SCRIPT)],
                env={
                    "HOME": home,
                    "PATH": f"{stubs or self.with_rex}:{os.path.dirname(subprocess.check_output(['/usr/bin/which', 'jq'], text=True).strip())}:/usr/bin:/bin",
                    "FAKE_REX_STATUS": status,
                    "FAKE_REX_EXIT": str(exit_code),
                },
                capture_output=True,
                text=True,
                check=False,
            )

    def test_passes_when_every_detected_agent_is_current_or_unsupported(self) -> None:
        run = self.run_update()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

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

    def test_skips_the_check_where_rex_is_not_installed(self) -> None:
        run = self.run_update(stubs=self.without_rex)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("Rex isn't installed", run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
