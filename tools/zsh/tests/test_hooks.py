#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Tests for tools/zsh/config/hooks.zsh: warn_secret_in_history, which keeps lines holding a literal
secret out of the history file, and the Python search paths the shell leaves unset. The venv and
highlighting hooks have their own files beside this one.

Run with: uv run tools/zsh/tests/test_hooks.py

The secret tests run the registered zshaddhistory hooks on given lines, and one drives a real
interactive zsh on a pseudo-terminal to read the history file it writes.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hooks_fixtures import (  # noqa: E402  (from the folder inserted on the path above)
    HOOKS,
    REPO,
    TOOLS,
    UTILS,
    Terminal,
)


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

        terminal = Terminal(
            self,
            ["zsh", "-i"],
            env={"HOME": str(root), "ZDOTDIR": str(root), "PATH": "/usr/bin:/bin", "TERM": "dumb"},
            cwd=root,
        )

        terminal.keep_reading(1.0)
        for line in lines:
            terminal.type_keys(f"{line}\n")
            terminal.keep_reading(0.3)
        terminal.process.wait(timeout=10)

        self.assertEqual(
            history.read_text().splitlines(), ["echo kept", 'true --api-key "$(true)"', "exit"]
        )


if __name__ == "__main__":
    unittest.main()
