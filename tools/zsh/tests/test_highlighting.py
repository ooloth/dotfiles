#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Tests for pause_highlighting_on_relative_pwd in tools/zsh/config/hooks.zsh, the precmd hook that
pauses zsh-syntax-highlighting while zsh can't resolve its folder and resumes it once it can.

Run with: uv run tools/zsh/tests/test_highlighting.py

Most tests run the registered precmd hooks in a bare zsh, as zsh does before each prompt, with PWD
set directly and ZSH_HIGHLIGHT_HIGHLIGHTERS set by hand, so they need neither the plugin nor a
deleted folder. One drives a real interactive zsh with the plugin loaded on a pseudo-terminal,
started in a deleted folder, and is skipped where the plugin isn't installed. The check that the
hook starts no other process is in test_venv.py, which traces startup, cd and prompts together.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hooks_fixtures import (  # noqa: E402  (from the folder inserted on the path above)
    BARE_ENV,
    EVERY_SHORT_PWD,
    HIGHLIGHT_HOOK,
    HOOKS,
    UTILS,
    Terminal,
    run_or_fail_on_hang,
)

# Runs the registered precmd hooks once for each PWD given as an argument, as zsh does before each
# prompt, and prints the highlighters after each
PROMPT_FOR_EACH_ARGUMENT = (
    'for value in "$@"; do\n'
    '  PWD="${value}"\n'
    "  for hook in $precmd_functions; do $hook; done\n"
    '  print -r -- "${PWD}: [${(j:,:)ZSH_HIGHLIGHT_HIGHLIGHTERS}]"\n'
    "done\n"
)


class HighlightingPausesWhilePwdIsRelative(unittest.TestCase):
    """Runs the registered precmd hooks, as zsh does before each prompt, with PWD set directly, so
    it needs neither the plugin nor a deleted folder."""

    def precmd_states(
        self, before: str, steps: list[str], after: str = ""
    ) -> subprocess.CompletedProcess[str]:
        """Source hooks.zsh between before and after, then run a prompt for each PWD in steps,
        which go to zsh as arguments rather than as script text."""
        script = f"source '{UTILS}'\n{before}source '{HOOKS}'\n{after}"
        script += (
            f"(( ${{precmd_functions[(Ie){HIGHLIGHT_HOOK}]}} ))"
            " && print registered || print not-registered\n"
        )
        script += PROMPT_FOR_EACH_ARGUMENT
        with tempfile.TemporaryDirectory() as directory:
            return run_or_fail_on_hang(
                self, ["zsh", "-f", "-c", script, "zsh", *steps], directory, BARE_ENV
            )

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

    def test_highlighters_set_after_a_pause_ends_are_kept_at_the_next_prompt(self) -> None:
        # Once a pause ends, the list it saved is spent: a list set after that is the one to keep,
        # and putting the saved one back again would undo it
        script = (
            f"source '{UTILS}'\nZSH_HIGHLIGHT_HIGHLIGHTERS=(main)\nsource '{HOOKS}'\n"
            "set -- . /\n"
            f"{PROMPT_FOR_EACH_ARGUMENT}"
            "ZSH_HIGHLIGHT_HIGHLIGHTERS=(main brackets)\n"
            "set -- / . /\n"
            f"{PROMPT_FOR_EACH_ARGUMENT}"
        )
        with tempfile.TemporaryDirectory() as directory:
            result = run_or_fail_on_hang(self, ["zsh", "-f", "-c", script], directory, BARE_ENV)
        self.assertEqual(
            result.stdout.splitlines(),
            [".: []", "/: [main]", "/: [main,brackets]", ".: []", "/: [main,brackets]"],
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


def installed(relative: str) -> Path | None:
    """The plugin file in the first of these that has it. core.zsh loads the plugins only from
    /opt/homebrew/share, Homebrew's prefix on Apple silicon and so on this Mac and on CI's
    macos-latest runner. /usr/local/share is Homebrew's prefix on an Intel Mac, and /usr/share is
    where the Debian packages that .agents/setup installs in an Amp orb put them. Debian 12 ships
    zsh-syntax-highlighting 0.7.1, whose path check walks up the same way (lines 1020-1028 of
    highlighters/main/main-highlighter.zsh in 0.7.1), so the test can fail there too."""
    for prefix in ("/opt/homebrew/share", "/usr/local/share", "/usr/share"):
        path = Path(prefix) / relative
        if path.exists():
            return path
    return None


PLUGIN = installed("zsh-syntax-highlighting/zsh-syntax-highlighting.zsh")
# core.zsh loads this one first. Both wrap the line editor's widgets, so the test loads it too where
# it is installed.
AUTOSUGGESTIONS = installed("zsh-autosuggestions/zsh-autosuggestions.zsh")


class TypingInADeletedFolder(unittest.TestCase):
    """Drives a real interactive zsh with zsh-syntax-highlighting loaded on a pseudo-terminal,
    because the plugin's hang happens only while the line editor redraws a typed buffer."""

    def test_typed_commands_run_and_highlighting_returns_after_cd(self) -> None:
        if PLUGIN is None:
            self.skipTest(
                "zsh-syntax-highlighting isn't installed under /opt/homebrew/share,"
                " /usr/local/share or /usr/share"
            )

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        deleted = root / "deleted"
        deleted.mkdir()
        existing = root / "existing"
        existing.mkdir()
        # In the order the real .zshrc loads them: core.zsh loads both plugins before hooks.zsh
        autosuggestions = f"source '{AUTOSUGGESTIONS}'\n" if AUTOSUGGESTIONS else ""
        # .zshrc prints PWD before the first prompt, without typing, which in a frozen shell would
        # never run
        (root / ".zshrc").write_text(
            f"source '{UTILS}'\n{autosuggestions}source '{PLUGIN}'\nsource '{HOOKS}'\nPS1='> '\n"
            'print -r -- "<pwd>${PWD}</pwd>"\n'
        )

        terminal = Terminal(
            self,
            ["/bin/sh", "-c", 'cd "$1" && rmdir "$1" && exec zsh -i', "sh", str(deleted)],
            env={**BARE_ENV, "ZDOTDIR": str(root), "TERM": "xterm-256color"},
            cwd=root,
        )

        self.assertTrue(
            terminal.wait_for(b"> ", 0),
            f"no prompt after starting in a deleted folder: {bytes(terminal.screen)!r}",
        )
        # A shell that resolved its folder after all can't freeze, so the test couldn't fail there
        pwd = bytes(terminal.screen).partition(b"<pwd>")[2].partition(b"</pwd>")[0]
        if pwd.startswith(b"/"):
            self.skipTest(f"this zsh resolved its folder to {pwd.decode(errors='replace')!r}")
        self.assertIn(b"<pwd>", terminal.screen, f"no PWD printed: {bytes(terminal.screen)!r}")

        # An unknown word is what reaches the plugin's path check, which walks up from PWD
        mark = terminal.type_keys("nosuchcommandxyz")
        # The highlighter does nothing while more keys are waiting (zsh-syntax-highlighting.zsh,
        # lines 214-215 in 0.8.0), so the next keys wait until the word is drawn and then a little
        # longer. zsh-autosuggestions draws the word before the highlighter checks it: its widgets
        # end with `zle -R` (zsh-autosuggestions.zsh, lines 476-488 in 0.7.1), and the highlighter
        # runs after the widget it wraps returns. Without the extra wait this test passed with the
        # hook removed. A frozen editor never runs the next command, and the next assertion
        # catches it.
        terminal.wait_for(b"nosuchcommandxyz", mark, seconds=1)
        terminal.keep_reading(0.5)
        mark = terminal.type_keys("\nprint RAN-$((6*7))\n")
        self.assertTrue(
            terminal.wait_for(b"RAN-42", mark),
            f"a command typed after an unknown word never ran: {bytes(terminal.screen[mark:])!r}",
        )

        mark = terminal.type_keys(f"cd '{existing}'\n")
        self.assertTrue(
            terminal.wait_for(b"> ", mark),
            f"no prompt after cd: {bytes(terminal.screen[mark:])!r}",
        )
        # The plugin draws a builtin such as print in green: the builtin style falls back to arg0,
        # which is fg=green (highlighters/main/main-highlighter.zsh, lines 65 and 112 in 0.8.0)
        mark = terminal.type_keys("print")
        self.assertTrue(
            terminal.wait_for(b"\x1b[32m", mark),
            f"typing print after cd to an existing folder wasn't highlighted:"
            f" {bytes(terminal.screen[mark:])!r}",
        )
        terminal.type_keys("\x15exit\n")


if __name__ == "__main__":
    unittest.main()
