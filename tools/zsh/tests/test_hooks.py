#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Tests for activate_venv in tools/zsh/config/hooks.zsh, which activates the nearest Python virtual
environment when zsh starts and on every cd, for the Python search paths the shell leaves unset, for
warn_secret_in_history, which keeps lines holding a literal secret out of the history file, and for
the Netskope certificate variables tools/zsh/config/tools.zsh exports without writing gcloud's
config.

Run with: uv run tools/zsh/tests/test_hooks.py

The venv tests build folders in a temporary directory, with fake activate scripts that set
VIRTUAL_ENV, then start a bare zsh in one of them, source the real file, and print VIRTUAL_ENV. A
few cd somewhere else afterwards, which runs the chpwd hook. The secret tests run the registered
zshaddhistory hooks on given lines, and one drives a real interactive zsh on a pseudo-terminal.
"""

from __future__ import annotations

import os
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


NETSKOPE_CA_VARIABLES = (
    "NETSKOPE_CA_BUNDLE",
    "CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE",
    "REQUESTS_CA_BUNDLE",
    "NODE_EXTRA_CA_CERTS",
    "CURL_CA_BUNDLE",
    "SSL_CERT_FILE",
    "HEX_CACERTS_PATH",
    "GRPC_DEFAULT_SSL_ROOTS_FILE_PATH",
)


class NetskopeCertificates(unittest.TestCase):
    """A shell that writes gcloud's config races every other shell starting with it, and a lost race
    drops core/account, so the work shell trusts Netskope's CA through variables alone."""

    bin: Path
    _stubs: tempfile.TemporaryDirectory

    @classmethod
    def setUpClass(cls) -> None:
        # One gcloud stub for every test, read-only, logging to the file each test names
        cls._stubs = tempfile.TemporaryDirectory()
        cls.bin = Path(cls._stubs.name).resolve() / "bin"
        cls.bin.mkdir()
        gcloud = cls.bin / "gcloud"
        gcloud.write_text('#!/bin/sh\necho "gcloud $*" >> "${GCLOUD_LOG}"\n')
        gcloud.chmod(0o755)
        cls.bin.chmod(0o555)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.bin.chmod(0o755)
        cls._stubs.cleanup()

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        self.home = root / "home"
        # IT's env.sh runs `gcloud config set` in the background whenever gcloud is on PATH. This
        # one runs it directly, so a shell that sources it leaves a line in the log
        netskope = self.home / ".config" / "netskope"
        netskope.mkdir(parents=True)
        (netskope / "env.sh").write_text("gcloud config set core/custom_ca_certs_file x\n")
        self.gcloud_log = root / "gcloud.log"

    def work_shell(self) -> dict[str, str]:
        script = f"source '{UTILS}'\nsource '{TOOLS}'\n" + "".join(
            f'print -r -- "{name}=${{{name}-<unset>}}"\n' for name in NETSKOPE_CA_VARIABLES
        )
        result = subprocess.run(
            ["zsh", "-f", "-c", script],
            env={
                "HOME": str(self.home),
                "PATH": f"{self.bin}:/usr/bin:/bin",
                "TERM": "dumb",
                # Any name but Air or Mini is the work laptop, as tools/macos/shell.zsh decides
                "COMPUTER_NAME": "work",
                "DOTFILES": str(REPO),
                "GCLOUD_LOG": str(self.gcloud_log),
            },
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        lines = (line.partition("=") for line in result.stdout.splitlines() if "=" in line)
        return {name: value for name, _, value in lines if name in NETSKOPE_CA_VARIABLES}

    def test_starting_a_work_shell_never_runs_gcloud(self) -> None:
        self.work_shell()
        calls = self.gcloud_log.read_text() if self.gcloud_log.exists() else ""
        self.assertEqual(calls, "")

    def test_a_work_shell_points_every_tool_at_the_netskope_bundle(self) -> None:
        bundle = str(self.home / ".config" / "netskope" / "nscacert_combined.pem")
        self.assertEqual(self.work_shell(), dict.fromkeys(NETSKOPE_CA_VARIABLES, bundle))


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
