#!/usr/bin/env -S uv run --offline --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Keeps a copy of every Claude Code session's logs, so they can still be read after Claude Code
deletes its own.

Run by hand, this saves the logs now and says what went wrong. Hooks in settings.json and the status
line run it in the background. tools/claude/README.md says what is copied and where.
"""

from __future__ import annotations

import argparse
import fcntl
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

# Claude Code can still be writing a turn's last messages when the hook runs: "The transcript file is
# written asynchronously" (https://code.claude.com/docs/en/hooks, read 2026-12-29)
SETTLE_S = 2
SAVE_LIMIT_S = 120
STOP_LIMIT_S = 5
TRY_EVERY_S = 5 * 60
WARN_AFTER_S = 2 * 24 * 3600


@dataclass(frozen=True)
class LogFolders:
    live: Path
    saved: Path
    lock_file: Path  # its modified time is when a save was last tried
    failing_since_file: Path  # its modified time is the first try since the last save that worked
    error_file: Path

    @classmethod
    def under(cls, home: Path) -> LogFolders:
        state = home / ".local" / "state" / "claude"
        return cls(
            live=home / ".claude" / "projects",
            saved=home / ".local" / "share" / "claude-sessions",
            lock_file=state / "session-logs.lock",
            failing_since_file=state / "session-logs-failing-since",
            error_file=state / "session-logs-error.txt",
        )


def note_try(folders: LogFolders) -> None:
    """Noted before each try, so a save that crashes or never starts still leads to the warning."""
    folders.lock_file.parent.mkdir(parents=True, exist_ok=True)
    folders.lock_file.touch()
    if not folders.failing_since_file.exists():
        folders.failing_since_file.touch()


def _start_rsync(folders: LogFolders) -> subprocess.Popen[str]:
    """Without --delete, a log Claude Code deletes stays saved."""
    return subprocess.Popen(
        ["/usr/bin/rsync", "-rt", f"{folders.live}/", f"{folders.saved}/"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        start_new_session=True,
    )


def _stop(rsync: subprocess.Popen[str]) -> None:
    """End both of rsync's processes. Asked first, it removes the log it was part-way through."""
    os.killpg(rsync.pid, signal.SIGTERM)
    try:
        rsync.communicate(timeout=STOP_LIMIT_S)
    except subprocess.TimeoutExpired:
        os.killpg(rsync.pid, signal.SIGKILL)
        rsync.communicate()


def _copy(folders: LogFolders) -> str | None:
    """Copy what changed, and return what went wrong."""
    folders.saved.mkdir(parents=True, exist_ok=True)
    folders.saved.chmod(0o700)
    rsync = _start_rsync(folders)
    try:
        _, errors = rsync.communicate(timeout=SAVE_LIMIT_S)
    except subprocess.TimeoutExpired:
        _stop(rsync)
        return f"rsync took longer than {SAVE_LIMIT_S} seconds"
    if rsync.returncode == 0:
        return None
    return errors.strip() or f"rsync exited {rsync.returncode}"


def save(folders: LogFolders) -> str | None:
    """Save the logs, and return what went wrong. A save already running is left to finish."""
    note_try(folders)
    with folders.lock_file.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return "another save is running"
        try:
            error = _copy(folders)
        except OSError as failure:
            error = str(failure)
        if error is None:
            folders.failing_since_file.unlink(missing_ok=True)
        else:
            folders.error_file.write_text(f"{time.strftime('%Y-%m-%d %H:%M')} {error}\n")
        return error


def start_save(home: Path) -> None:
    """Save in a process of its own, because Claude Code ends a hook when its session exits."""
    subprocess.Popen(
        [sys.executable, __file__, "--background"],
        cwd=home,  # the session's own folder can be deleted while the save runs
        env={**os.environ, "HOME": str(home)},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def _modified(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except FileNotFoundError:
        return None


def check_saving(home: Path, now: float) -> str | None:
    """Start a save when none was tried lately, and return what the status line warns about."""
    folders = LogFolders.under(home)
    failing_since = _modified(folders.failing_since_file)
    if now - (_modified(folders.lock_file) or 0) >= TRY_EVERY_S:
        note_try(folders)
        start_save(home)
    if failing_since is None or now - failing_since < WARN_AFTER_S:
        return None
    day = time.strftime("%b %-d", time.localtime(failing_since))
    return f"logs not all saved since {day}: run save-logs"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument(
        "--hook", action="store_true", help="start a save in the background and return at once"
    )
    parser.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.hook:
        start_save(Path.home())
        return 0
    if options.background:
        time.sleep(SETTLE_S)
    error = save(LogFolders.under(Path.home()))
    print("Session logs saved." if error is None else f"Not all session logs were saved: {error}")
    return 0 if error is None else 1


if __name__ == "__main__":
    sys.exit(main())
