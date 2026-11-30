"""Shared setup for the tests of tools/zsh/config/hooks.zsh: the repo paths, the environment a bare
zsh starts with, fake venvs, a runner that turns a hang into a named test failure, and a
pseudo-terminal that a test can type into.

The hook test files beside this one import it by name, from the folder they put on the import
path.
"""

from __future__ import annotations

import itertools
import os
import select
import subprocess
import sys
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
UTILS = REPO / "tools" / "zsh" / "utils.zsh"
HOOKS = REPO / "tools" / "zsh" / "config" / "hooks.zsh"
TOOLS = REPO / "tools" / "zsh" / "config" / "tools.zsh"

# How long run_or_fail_on_hang lets one zsh script run before it calls the script hung. The longest,
# thousands of prompts or traced searches in one zsh, takes about a second, so this only needs to
# outlast a busy machine.
SCRIPT_TIMEOUT = 5

BARE_ENV = {
    "HOME": os.environ["HOME"],
    "PATH": "/usr/bin:/bin",
    "TERM": "dumb",
    # tools/macos/shell.zsh, which utils.zsh sources, reads the machine from this, and from scutil
    # when it is unset
    "COMPUTER_NAME": "Air",
    "DOTFILES": str(REPO),
}

# The precmd hook hooks.zsh adds so zsh-syntax-highlighting never runs its own walk up from a
# relative PWD, which never ends
HIGHLIGHT_HOOK = "pause_highlighting_on_relative_pwd"

# Every PWD of 0 to 6 characters from these: relative, the root, repeated slashes, dot segments and
# spaces
PWD_ALPHABET = ("/", "a", ".", " ")
EVERY_SHORT_PWD: list[str] = [
    "".join(characters)
    for length in range(7)
    for characters in itertools.product(PWD_ALPHABET, repeat=length)
]

# zsh prints each command it runs to stderr under xtrace, prefixed with PS4. Putting ZSH_SUBSHELL in
# PS4 shows which commands ran in a forked process: a command substitution, a subshell, or an
# external command, each of which counts 1 or more where the shell itself counts 0.
TRACE_PS4 = "PS4='+<${ZSH_SUBSHELL}>'\nsetopt prompt_subst\n"


def make_venv(venv: Path) -> Path:
    """Write a venv whose activate script sets VIRTUAL_ENV and defines a deactivate that removes
    itself, which is all of a real one that the hooks rely on."""
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "activate").write_text(
        f'export VIRTUAL_ENV="{venv}"\ndeactivate() {{ unset -f deactivate; }}\n'
    )
    return venv


def as_text(output: str | bytes | None) -> str:
    if isinstance(output, bytes):
        return output.decode(errors="replace")
    return output or ""


def run_or_fail_on_hang(
    test: unittest.TestCase,
    argv: list[str],
    cwd: Path | str,
    env: dict[str, str],
    timeout: float = SCRIPT_TIMEOUT,
) -> subprocess.CompletedProcess[str]:
    """Run argv, failing the test by name when it is still running after the timeout, because a
    hang is the failure these tests look for, and a timeout error would hide that. subprocess.run
    kills the process before it raises, so a hang leaves nothing running."""
    try:
        return subprocess.run(
            argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired as hung:
        test.fail(
            f"zsh hung: still running {timeout} s after it started, with output"
            f" {as_text(hung.stdout)!r} and errors {as_text(hung.stderr)!r}"
        )


# Runs in the child before the shell: a new session whose controlling terminal is the
# pseudo-terminal on its standard input, then the shell in its place. Closing the leader then hangs
# the shell up, so a shell frozen in a loop still exits when the test ends or pytest is killed.
TAKE_TERMINAL = (
    "import fcntl, os, sys, termios\n"
    "os.setsid()\n"
    "fcntl.ioctl(0, termios.TIOCSCTTY, 0)\n"
    "os.execvp(sys.argv[1], sys.argv[1:])\n"
)


class Terminal:
    """A program running on a pseudo-terminal as its controlling terminal, with everything it
    printed kept in screen. The test's cleanups hang it up, kill it and reap it."""

    def __init__(
        self, test: unittest.TestCase, argv: list[str], env: dict[str, str], cwd: Path
    ) -> None:
        import pty

        self.leader, follower = pty.openpty()
        self.process = subprocess.Popen(
            [sys.executable, "-c", TAKE_TERMINAL, *argv],
            stdin=follower,
            stdout=follower,
            stderr=follower,
            env=env,
            cwd=cwd,
        )
        os.close(follower)
        self.screen = bytearray()
        # Cleanups run last first: hang up, then kill whatever ignored the hangup, then reap it
        test.addCleanup(self.process.wait, 5)
        test.addCleanup(self.process.kill)
        test.addCleanup(os.close, self.leader)

    def read_until(self, deadline: float, expected: bytes | None = None, since: int = 0) -> bool:
        while expected is None or expected not in self.screen[since:]:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            ready, _, _ = select.select([self.leader], [], [], min(remaining, 0.05))
            if ready:
                try:
                    self.screen.extend(os.read(self.leader, 4096))
                except OSError:
                    return False
        return True

    def wait_for(self, expected: bytes, since: int, seconds: float = 5) -> bool:
        return self.read_until(time.monotonic() + seconds, expected, since)

    def keep_reading(self, seconds: float) -> None:
        self.read_until(time.monotonic() + seconds)

    def type_keys(self, keys: str) -> int:
        """Send keys and return where what they print starts in screen."""
        mark = len(self.screen)
        os.write(self.leader, keys.encode())
        return mark
