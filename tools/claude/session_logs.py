#!/usr/bin/env -S uv run --offline --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Keeps a copy of every Claude Code session's logs, so they can still be read after Claude Code
deletes its own.

Claude Code deletes a session's transcript, its subagents' transcripts and its tool output once the
session has gone unused for cleanupPeriodDays, a setting in config/settings.json. This script copies
every file in ~/.claude/projects to ~/.local/share/claude-sessions, laid out the same way. A log
whose copy has the same size and modified time needs no save, so no separate list says which logs
are saved.

The Stop, SessionStart and SessionEnd hooks in settings.json run it with --hook, which starts a save
as a process of its own and returns at once, so no turn waits and a session that exits does not kill
the save. ~/.local/state/claude/session-logs.json records how the last save went.

Run with: tools/claude/session_logs.py [--save]. With no argument it prints how the last save went,
and with --save it saves first.

session_log_warning.py reads the record for the status line, which warns when saving stops.
"""

from __future__ import annotations

import fcntl
import filecmp
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import NewType, assert_never

# Claude Code can still be writing a turn's last messages when the hook runs
SETTLE_S = 2
COPY_LIMIT_S = 20  # one log
COPYING_LIMIT_S = 90  # all of one save's logs
# From when a save holds the lock. The system enforces it with a timer, so a stuck save cannot keep
# the lock and block later ones.
PROCESS_LIMIT_S = 120
LOCK_WAIT_S = 150
assert COPYING_LIMIT_S + COPY_LIMIT_S < PROCESS_LIMIT_S, "a save could be ended before it records"
assert PROCESS_LIMIT_S < LOCK_WAIT_S, (
    "a waiting save could give up before the one it waits for ends"
)
CHUNK_BYTES = 1 << 20
RAN_OUT_OF_TIME = "the save ran out of time"

# A log's path below the live folder, which is also its path below the saved one
LogName = NewType("LogName", str)


@dataclass(frozen=True)
class LogStamp:
    size_bytes: int
    modified_ns: int


@dataclass(frozen=True)
class FolderFailure:
    """A folder that could not be read, or one entry in it that cannot be copied, such as a link to
    another folder."""

    folder: str
    reason: str


@dataclass(frozen=True)
class LiveLogs:
    logs: Mapping[LogName, LogStamp]
    unlisted_folders: tuple[FolderFailure, ...]


class SavedState(Enum):
    UP_TO_DATE = auto()
    NO_SAVED_COPY = auto()
    OUT_OF_DATE = auto()


class LiveChange(Enum):
    """How a live log's content differs from its saved copy's."""

    ADDED_TO = auto()  # begins with everything saved, identical content included
    CUT_SHORT = auto()  # shorter, and only the start of what is saved
    REWRITTEN = auto()  # neither


class LogKind(Enum):
    APPEND_ONLY = auto()
    REWRITTEN_IN_PLACE = auto()


class SaveStep(Enum):
    REPLACE_SAVED = auto()
    KEEP_SAVED = auto()
    SET_SAVED_ASIDE = auto()


@dataclass(frozen=True)
class UnsavedLog:
    log: LogName
    first_failed_at: float  # Unix seconds, carried forward until this log is saved
    reason: str


@dataclass(frozen=True)
class CompletedSave:
    finished_at: float  # Unix seconds
    copied_count: int
    unsaved_logs: tuple[UnsavedLog, ...] = ()
    unlisted_folders: tuple[FolderFailure, ...] = ()


@dataclass(frozen=True)
class SaveCrash:
    crashed_at: float  # Unix seconds
    reason: str


@dataclass(frozen=True)
class SaveRecord:
    last_completed: CompletedSave | None = None
    last_crash: SaveCrash | None = None  # only while it is newer than last_completed


@dataclass(frozen=True)
class LogPaths:
    live: Path
    saved: Path
    lock: Path
    record: Path
    request: Path  # when the status line last requested a save (session_log_warning.py)

    @classmethod
    def under(cls, home: Path) -> LogPaths:
        state = home / ".local" / "state" / "claude"
        return cls(
            live=home / ".claude" / "projects",
            saved=home / ".local" / "share" / "claude-sessions",
            lock=state / "session-logs.lock",
            record=state / "session-logs.json",
            request=state / "session-logs-request.json",
        )

    @property
    def partial(self) -> Path:
        """The one temporary copy, inside the saved folder so it is as private and can be renamed
        into place. Saves run one at a time, so they never share it."""
        return self.saved / ".partial"


def _reason(error: BaseException) -> str:
    """What went wrong with one log or folder, in the system's own words and without its path."""
    match error:
        case subprocess.TimeoutExpired():
            return f"the copy took longer than {COPY_LIMIT_S} seconds"
        case OSError(strerror=str(text)):
            return text
        case _:
            return str(error) or type(error).__name__


def _below(folder: Path, name: LogName) -> Path:
    path = folder / name
    assert path.is_relative_to(folder) and ".." not in path.parts, f"{name} leaves {folder}"
    return path


def list_live_logs(live: Path) -> LiveLogs:
    """Every file below the live folder. Claude Code deletes old sessions in the background, so
    whatever is gone by the time it is looked at is left out, as is a live folder not made yet."""
    logs: dict[LogName, LogStamp] = {}
    unlisted: list[FolderFailure] = []

    def report(path: Path, reason: str) -> None:
        unlisted.append(FolderFailure(str(path.relative_to(live)), reason))

    def not_listed(error: OSError) -> None:
        if not isinstance(error, FileNotFoundError):
            report(Path(error.filename), _reason(error))

    for folder, folders, files in os.walk(live, onerror=not_listed):
        for name in folders:
            if (Path(folder) / name).is_symlink():
                report(Path(folder) / name, "a linked folder is not copied")
        for name in files:
            path = Path(folder) / name
            try:
                found = os.stat(path)
            except FileNotFoundError:
                continue
            except OSError as error:
                report(path, _reason(error))
                continue
            if stat.S_ISREG(found.st_mode):
                log = LogName(str(path.relative_to(live)))
                logs[log] = LogStamp(found.st_size, found.st_mtime_ns)
            else:
                report(path, "not a regular file")
    return LiveLogs(logs, tuple(unlisted))


def _saved_stamp(saved: Path) -> LogStamp | None:
    """The saved copy's stamp, or None only when there is no copy. Any other failure to look raises,
    because a copy that could not be read must not be taken for a missing one."""
    try:
        found = os.stat(saved)
    except FileNotFoundError:
        return None
    return LogStamp(found.st_size, found.st_mtime_ns)


def compare_stamps(live: LogStamp, saved: LogStamp | None) -> SavedState:
    if saved is None:
        return SavedState.NO_SAVED_COPY
    return SavedState.UP_TO_DATE if live == saved else SavedState.OUT_OF_DATE


def compare_contents(new: Path, saved: Path) -> LiveChange:
    new_size, saved_size = new.stat().st_size, saved.stat().st_size
    left = min(new_size, saved_size)
    with new.open("rb") as new_file, saved.open("rb") as saved_file:
        while left > 0:
            size = min(left, CHUNK_BYTES)
            if new_file.read(size) != saved_file.read(size):
                return LiveChange.REWRITTEN
            left -= size
    return LiveChange.ADDED_TO if new_size >= saved_size else LiveChange.CUT_SHORT


def kind_of(name: LogName) -> LogKind:
    """Only the kinds Claude Code has been seen to rewrite are REWRITTEN_IN_PLACE, so an earlier
    version of any other kind, including one nobody has seen yet, is kept."""
    path = Path(name)
    rewritten = name.endswith(".meta.json") or "memory" in path.parts[1:-1]
    return LogKind.REWRITTEN_IN_PLACE if rewritten else LogKind.APPEND_ONLY


def choose_step(kind: LogKind, change: LiveChange) -> SaveStep:
    match change:
        case LiveChange.ADDED_TO:
            return SaveStep.REPLACE_SAVED
        case LiveChange.CUT_SHORT:
            return SaveStep.KEEP_SAVED
        case LiveChange.REWRITTEN:
            match kind:
                case LogKind.APPEND_ONLY:
                    return SaveStep.SET_SAVED_ASIDE
                case LogKind.REWRITTEN_IN_PLACE:
                    return SaveStep.REPLACE_SAVED
                case _:
                    assert_never(kind)
        case _:
            assert_never(change)


def copy_file(live: Path, partial: Path) -> None:
    """Copy a log with its modified time. On macOS, -c makes the copy share the live file's disk
    space until Claude Code deletes the live one; Linux's cp has no -c."""
    partial.unlink(missing_ok=True)
    flags = "-cp" if sys.platform == "darwin" else "-p"
    done = subprocess.run(
        ["/bin/cp", flags, str(live), str(partial)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=COPY_LIMIT_S,
        check=False,
    )
    if done.returncode != 0:
        if not live.exists():
            raise FileNotFoundError(f"{live} was deleted before it was copied")
        # cp prints "cp: <path>: <what went wrong>"
        raise OSError(f"cp failed: {done.stderr.strip().rpartition(': ')[2]}")


def _set_aside(saved: Path, stamp: LogStamp) -> None:
    aside = saved.with_name(f"{saved.name}.before-{stamp.modified_ns}")
    if not aside.exists():
        os.replace(saved, aside)
    elif not filecmp.cmp(saved, aside, shallow=False):
        raise FileExistsError(f"{aside.name} already holds another version")


def _save_log(paths: LogPaths, name: LogName, live_stamp: LogStamp) -> bool:
    """Bring one log's saved copy up to date. Returns whether the live log was copied into place."""
    live, saved = _below(paths.live, name), _below(paths.saved, name)
    saved_stamp = _saved_stamp(saved)
    if compare_stamps(live_stamp, saved_stamp) is SavedState.UP_TO_DATE:
        return False
    try:
        copy_file(live, paths.partial)
    except FileNotFoundError:
        return False
    if saved_stamp is None:
        saved.parent.mkdir(parents=True, exist_ok=True)
        os.replace(paths.partial, saved)
        return True
    # Decided from the copy, never the live log, which Claude Code can change at any moment
    kind = kind_of(name)
    step = choose_step(kind, compare_contents(paths.partial, saved))
    match step:
        case SaveStep.KEEP_SAVED:
            paths.partial.unlink()
            return False
        case SaveStep.SET_SAVED_ASIDE:
            _set_aside(saved, saved_stamp)
        case SaveStep.REPLACE_SAVED:
            copied_size = paths.partial.stat().st_size
            assert kind is LogKind.REWRITTEN_IN_PLACE or copied_size >= saved_stamp.size_bytes, (
                f"a copy of {copied_size} bytes is shorter than the {saved_stamp.size_bytes} saved"
            )
        case _:
            assert_never(step)
    os.replace(paths.partial, saved)
    return True


def _turn_in_line(before: UnsavedLog | None) -> int:
    """Logs that failed go last, so ones that hang cannot use up every save, and ones the last save
    did not reach go ahead of them, so they are reached."""
    if before is None:
        return 0
    return 1 if before.reason == RAN_OUT_OF_TIME else 2


def save_logs(paths: LogPaths, previous: SaveRecord) -> CompletedSave:
    """Copy every log that differs from its saved copy. A log that fails is recorded with its reason
    and does not stop the others, whatever went wrong with it."""
    paths.saved.mkdir(parents=True, exist_ok=True)
    paths.saved.chmod(0o700)
    started = time.monotonic()
    now = time.time()
    before = previous.last_completed.unsaved_logs if previous.last_completed else ()
    unsaved_before = {unsaved.log: unsaved for unsaved in before}
    live = list_live_logs(paths.live)
    copied_count = 0
    unsaved: list[UnsavedLog] = []

    def record_unsaved(name: LogName, reason: str) -> None:
        earlier = unsaved_before.get(name)
        unsaved.append(UnsavedLog(name, earlier.first_failed_at if earlier else now, reason))

    for name in sorted(live.logs, key=lambda log: (_turn_in_line(unsaved_before.get(log)), log)):
        if time.monotonic() - started >= COPYING_LIMIT_S:
            record_unsaved(name, RAN_OUT_OF_TIME)
            continue
        try:
            copied_count += _save_log(paths, name, live.logs[name])
        except Exception as error:  # any failure, so one log never stops the rest being saved
            record_unsaved(name, _reason(error))
    return CompletedSave(time.time(), copied_count, tuple(unsaved), live.unlisted_folders)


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


def write_json(path: Path, data: Mapping[str, object]) -> None:
    """Replace a JSON file whole, so a reader never sees part of one. The temporary file is readable
    only by this account, and so is what replaces the file, because failures name projects."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        json.dump(data, tmp, indent=2)
    os.replace(tmp.name, path)


def read_record(path: Path) -> SaveRecord:
    """How the last save went. A record that is missing or cannot be read counts as none."""
    try:
        return _parse_record(json.loads(path.read_text()))
    except OSError, ValueError, KeyError, TypeError:
        return SaveRecord()


def _parse_record(value: object) -> SaveRecord:
    data = mapping(value)
    completed, crash = data["last_completed"], data["last_crash"]
    return SaveRecord(
        last_completed=None if completed is None else _parse_completed(mapping(completed)),
        last_crash=None if crash is None else _parse_crash(mapping(crash)),
    )


def _parse_crash(data: Mapping[str, object]) -> SaveCrash:
    return SaveCrash(number(data["crashed_at"]), str(data["reason"]))


def _parse_completed(data: Mapping[str, object]) -> CompletedSave:
    return CompletedSave(
        finished_at=number(data["finished_at"]),
        copied_count=int(number(data["copied_count"])),
        unsaved_logs=tuple(
            UnsavedLog(LogName(str(u["log"])), number(u["first_failed_at"]), str(u["reason"]))
            for u in _mappings(data["unsaved_logs"])
        ),
        unlisted_folders=tuple(
            FolderFailure(str(f["folder"]), str(f["reason"]))
            for f in _mappings(data["unlisted_folders"])
        ),
    )


def mapping(value: object) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise TypeError(f"{value!r} is not an object")
    return {str(key): item for key, item in value.items()}


def _mappings(value: object) -> list[Mapping[str, object]]:
    if not isinstance(value, list):
        raise TypeError(f"{value!r} is not a list")
    return [mapping(item) for item in value]


def number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{value!r} is not a number")
    return value


def run_save(paths: LogPaths) -> int:
    """Save every log once and record how it went."""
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
            crash = SaveCrash(time.time(), f"{type(error).__name__}: {error}")
            write_json(paths.record, asdict(SaveRecord(previous.last_completed, crash)))
            return 1
        write_json(paths.record, asdict(record))
    return 0


def start_save(home: Path) -> None:
    """Start a save in a process of its own, which a session that exits does not take with it."""
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--save"],
        cwd=home,  # the session's own folder can be deleted while the save runs
        env={**os.environ, "HOME": str(home)},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def _when(at: float) -> str:
    return f"{datetime.fromtimestamp(at):%b %d %H:%M}"


def describe(record: SaveRecord) -> str:
    completed, crash = record.last_completed, record.last_crash
    lines = [
        "No save has finished."
        if completed is None
        else f"Last save finished {_when(completed.finished_at)}: {completed.copied_count} copied."
    ]
    if crash is not None:
        lines.append(f"A save crashed {_when(crash.crashed_at)}: {crash.reason}")
    if completed is not None:
        lines += [
            f"Unsaved since {_when(u.first_failed_at)}: {u.log} ({u.reason})"
            for u in completed.unsaved_logs
        ]
        lines += [f"Not read: {f.folder} ({f.reason})" for f in completed.unlisted_folders]
    return "\n".join(lines)


def main(argv: list[str], home: Path) -> int:
    paths = LogPaths.under(home)
    match argv:
        case []:
            print(describe(read_record(paths.record)))
            return 0
        case ["--hook"]:
            start_save(home)
            return 0
        case ["--save"]:
            status = run_save(paths)
            print(describe(read_record(paths.record)))
            return status
        case _:
            print("Usage: session_logs.py [--save]", file=sys.stderr)
            return 1  # never 2, which from a Stop hook keeps Claude working


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], Path.home()))
