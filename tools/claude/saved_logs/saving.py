"""Runs one save of session logs at a time, in a process of its own."""

from __future__ import annotations

import fcntl
import os
import signal
import subprocess
import sys
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from saved_logs.copying import COPY_LIMIT_S, COPYING_LIMIT_S, save_logs
from saved_logs.last_save import LogPaths, SaveCrash, SaveRecord, read_record
from saved_logs.state_file import UnixSeconds, write_json

SCRIPT = Path(__file__).resolve().parent.parent / "session_logs.py"

# Claude Code can still be writing a turn's last messages when the hook runs
SETTLE_S = 2
# From when a save holds the lock. The system enforces it with a timer, so a stuck save cannot keep
# the lock and block later ones.
PROCESS_LIMIT_S = 120
LOCK_WAIT_S = 150
assert COPYING_LIMIT_S + COPY_LIMIT_S < PROCESS_LIMIT_S, "a save could be ended before it records"
assert PROCESS_LIMIT_S < LOCK_WAIT_S, (
    "a waiting save could give up before the one it waits for ends"
)


@contextmanager
def _one_save_at_a_time(lock: Path) -> Generator[bool]:
    """Yields whether this save may run. One that waits LOCK_WAIT_S may not, and need not: another
    save has started since it was requested."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + LOCK_WAIT_S
    with open(lock, "a", opener=lambda path, flags: os.open(path, flags, 0o600)) as handle:
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    yield False
                    return
                time.sleep(0.05)
            else:
                break
        yield True  # closing the file releases the lock, and so does the process ending


def run_save(paths: LogPaths) -> int:
    time.sleep(SETTLE_S)
    with _one_save_at_a_time(paths.lock) as may_run:
        if not may_run:
            return 0
        # Ends this process if it is still running then, which also releases the lock
        signal.alarm(PROCESS_LIMIT_S)
        previous = read_record(paths.record)
        try:
            record = SaveRecord(last_completed=save_logs(paths, previous))
        except Exception as error:  # any failure, so the record says why saving stopped
            crash = SaveCrash(UnixSeconds(time.time()), f"{type(error).__name__}: {error}")
            write_json(paths.record, asdict(SaveRecord(previous.last_completed, crash)))
            return 1
        write_json(paths.record, asdict(record))
    return 0


def start_save(home: Path) -> None:
    """Start a save in a process of its own, which a session that exits does not take with it."""
    subprocess.Popen(
        [sys.executable, str(SCRIPT), "--save"],
        cwd=home,  # the session's own folder can be deleted while the save runs
        env={**os.environ, "HOME": str(home)},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
