"""Tests for the provider switch and the saving of session logs in
tools/claude/config/settings.json.

Run with: uv run --locked pytest tools/claude/tests/test_settings.py

`CLAUDE_CODE_USE_VERTEX` in the settings file's `env` block moves every running session between the
subscription and Vertex AI. On the work laptop it is "1" while sessions use Vertex AI, and ""
otherwise. Every machine reads the committed file, so a commit made while it is "1" would start
personal Macs, which have no Vertex AI project, on Vertex AI.
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
SETTINGS = "tools/claude/config/settings.json"
SWITCH = "CLAUDE_CODE_USE_VERTEX"


class ProviderSwitch(unittest.TestCase):
    def test_the_settings_file_holds_the_switch(self) -> None:
        # A running session moves back to the subscription only when the value is set to "", since
        # removing a variable from the file does not unset it there
        env = json.loads((REPO / SETTINGS).read_text())["env"]
        self.assertIn(env.get(SWITCH), ("", "1"))

    def test_the_committed_settings_file_has_the_switch_off(self) -> None:
        # Reads the last commit, not the working copy, which is "1" while the work laptop is on
        # Vertex AI
        committed = subprocess.run(
            ["git", "-C", str(REPO), "show", f"HEAD:{SETTINGS}"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertNotEqual(json.loads(committed)["env"].get(SWITCH), "1")


class SavingSessionLogs(unittest.TestCase):
    COMMAND = (
        "uv run --quiet --offline --script "
        "~/Repos/ooloth/dotfiles/tools/claude/session_logs.py --hook || exit 1"
    )

    def test_a_save_starts_when_a_turn_ends_and_when_a_session_starts_or_ends(self) -> None:
        hooks = json.loads((REPO / SETTINGS).read_text())["hooks"]
        for event in ("Stop", "SessionStart", "SessionEnd"):
            with self.subTest(event=event):
                entries = [
                    (entry.get("matcher"), hook.get("timeout"))
                    for entry in hooks[event]
                    for hook in entry["hooks"]
                    if hook["command"] == self.COMMAND
                ]
                # With no matcher, a hook runs on every occurrence of its event
                # (https://code.claude.com/docs/en/hooks, read 2026-12-29)
                self.assertEqual(entries, [(None, 5)])

    def test_logs_are_kept_long_enough_to_act_on_a_warning_that_saving_failed(self) -> None:
        sys.path.insert(0, str(REPO / "tools" / "claude"))
        import session_logs

        kept_s = json.loads((REPO / SETTINGS).read_text())["cleanupPeriodDays"] * 24 * 3600
        days_to_act = 8  # a judgement, not a measured limit
        self.assertGreaterEqual(kept_s, session_logs.WARN_AFTER_S + days_to_act * 24 * 3600)
