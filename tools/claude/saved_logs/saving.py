"""Runs one save of session logs at a time, in a process of its own."""

from __future__ import annotations

import fcntl
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import IO

from saved_logs.copying import COPY_LIMIT_S, COPYING_LIMIT_S, save_logs
from saved_logs.last_save import (
    CompletedSave,
    LogName,
    LogPaths,
    UnreadableRecord,
    read_last_save,
    when,
)
from saved_logs.state_file import UnixSeconds, write_json

SCRIPT = Path(__file__).resolve().parent.parent / "session_logs.py"

# Claude Code can still be writing a turn's last messages when the hook runs: "The transcript file is
# written asynchronously" (https://code.claude.com/docs/en/hooks, read 2026-12-29)
SETTLE_S = 2
# From when a save holds the lock. The system enforces it with a timer, so a stuck save cannot keep
# the lock and block later ones.
PROCESS_LIMIT_S = 120
LOCK_WAIT_S = 150
assert COPYING_LIMIT_S + COPY_LIMIT_S < PROCESS_LIMIT_S, "a save could be ended before it records"
assert PROCESS_LIMIT_S < LOCK_WAIT_S, (
    "a waiting save could give up before the one it waits for ends"
)
ERRORS_KEPT_BYTES = 64 * 1024


@dataclass(frozen=True)
class Finished:
    completed: CompletedSave


@dataclass(frozen=True)
class AnotherSaveRunning:
    waited_s: float


@dataclass(frozen=True)
class Failed:
    reason: str


SaveRun = Finished | AnotherSaveRunning | Failed


def report_error(text: str) -> None:
    """Print a dated line where a person reads it: the terminal, or for a save started in the
    background, the errors file."""
    print(f"{when(UnixSeconds(time.time()))} {' '.join(text.split())}", file=sys.stderr)


class StepNotes:
    """The step the running save is on, kept in the lock file so that it outlives a save that is
    ended. Steps that ended a save stay until a save records them."""

    def __init__(self, lock: IO[str]) -> None:
        self._lock = lock

    def that_ended_saves(self) -> list[str]:
        self._lock.seek(0)
        steps = []
        for line in self._lock.read().splitlines():
            try:
                steps.append(str(json.loads(line)))
            except ValueError:  # the save was ended while writing it
                continue
        return steps

    @contextmanager
    def during(self, step: str) -> Generator[None]:
        before = os.fstat(self._lock.fileno()).st_size
        self._lock.write(json.dumps(step) + "\n")
        self._lock.flush()
        try:
            yield
        finally:
            os.ftruncate(self._lock.fileno(), before)

    def clear(self) -> None:
        os.ftruncate(self._lock.fileno(), 0)


@contextmanager
def _one_save_at_a_time(
    lock: Path, on_wait: Callable[[], None]
) -> Generator[StepNotes | AnotherSaveRunning]:
    """Waits for its turn. A save that waits LOCK_WAIT_S does not get one, and need not: another
    save has started since it was requested."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with open(lock, "a+", opener=lambda path, flags: os.open(path, flags, 0o600)) as handle:
        told = False
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                waited = time.monotonic() - started
                if waited >= LOCK_WAIT_S:
                    yield AnotherSaveRunning(waited)
                    return
                if not told:
                    on_wait()
                    told = True
                time.sleep(0.05)
            else:
                break
        yield StepNotes(handle)  # closing the file releases the lock, as does the process ending


def _save_and_record(paths: LogPaths, notes: StepNotes) -> CompletedSave:
    last = read_last_save(paths.record)
    if isinstance(last, UnreadableRecord):
        report_error(f"the record of the last save could not be read: {last.reason}")
        os.replace(paths.record, paths.unreadable_record)
    ended = notes.that_ended_saves()
    for step in ended:
        report_error(f"a save was ended while working on {step}")
    names = frozenset(LogName(step) for step in ended)
    completed = None
    for completed in save_logs(paths, last, names, notes.during):
        write_json(paths.record, asdict(completed))
        notes.clear()
    assert completed is not None, "a save ended without saying how it went"
    return completed


def run_save(paths: LogPaths, on_wait: Callable[[], None] = lambda: None) -> SaveRun:
    time.sleep(SETTLE_S)
    try:
        with _one_save_at_a_time(paths.lock, on_wait) as turn:
            if isinstance(turn, AnotherSaveRunning):
                return turn
            signal.alarm(PROCESS_LIMIT_S)
            try:
                return Finished(_save_and_record(paths, turn))
            finally:
                signal.alarm(0)
    except Exception as error:  # any failure, so whoever started the save learns why
        return Failed(f"{type(error).__name__}: {error}")


def _open_errors(path: Path) -> IO[bytes] | None:
    """The file a background save's errors go to, started again once it is large, or None when it
    cannot be opened, because a save matters more than its errors."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        large = path.exists() and path.stat().st_size > ERRORS_KEPT_BYTES
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | (os.O_TRUNC if large else 0)
        return os.fdopen(os.open(path, flags, 0o600), "ab")
    except OSError:
        return None


def start_save(home: Path) -> None:
    """Start a save in a process of its own, which a session that exits does not take with it."""
    errors = _open_errors(LogPaths.under(home).errors)
    try:
        subprocess.Popen(
            [sys.executable, str(SCRIPT), "--save"],
            cwd=home,  # the session's own folder can be deleted while the save runs
            env={**os.environ, "HOME": str(home)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL if errors is None else errors,
            start_new_session=True,
        )
    finally:
        if errors is not None:
            errors.close()
