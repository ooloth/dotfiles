"""Copies the logs that changed, deciding what to do with each from its copy, never the live log."""

from __future__ import annotations

import filecmp
import os
import stat
import subprocess
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from typing import assert_never

from saved_logs.last_save import (
    CompletedSave,
    LogName,
    LogPaths,
    SaveRecord,
    UnreadPath,
    UnsavedLog,
    WhyUnsaved,
)
from saved_logs.state_file import UnixSeconds

COPY_LIMIT_S = 20  # one log
COPYING_LIMIT_S = 90  # all of one save's logs
CHUNK_BYTES = 1 << 20


@dataclass(frozen=True)
class LogStamp:
    size_bytes: int
    modified_ns: int


@dataclass(frozen=True)
class LiveLogs:
    logs: Mapping[LogName, LogStamp]
    unread_paths: tuple[UnreadPath, ...]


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
    unread: list[UnreadPath] = []

    def report(path: Path, reason: str) -> None:
        unread.append(UnreadPath(str(path.relative_to(live)), reason))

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
    return LiveLogs(logs, tuple(unread))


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


def _copy_if_unsaved(paths: LogPaths, name: LogName, live_stamp: LogStamp) -> bool:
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
    match before.why:
        case WhyUnsaved.NOT_REACHED:
            return 1
        case WhyUnsaved.COPY_FAILED:
            return 2
        case _:
            assert_never(before.why)


def save_logs(paths: LogPaths, previous: SaveRecord) -> CompletedSave:
    paths.saved.mkdir(parents=True, exist_ok=True)
    paths.saved.chmod(0o700)
    started = time.monotonic()
    now = UnixSeconds(time.time())
    before = previous.last_completed.unsaved_logs if previous.last_completed else ()
    unsaved_before = {unsaved.log: unsaved for unsaved in before}
    live = list_live_logs(paths.live)
    copied_count = 0
    unsaved: list[UnsavedLog] = []

    def record_unsaved(name: LogName, why: WhyUnsaved, detail: str) -> None:
        earlier = unsaved_before.get(name)
        unsaved.append(UnsavedLog(name, earlier.unsaved_since if earlier else now, why, detail))

    for name in sorted(live.logs, key=lambda log: (_turn_in_line(unsaved_before.get(log)), log)):
        if time.monotonic() - started >= COPYING_LIMIT_S:
            record_unsaved(name, WhyUnsaved.NOT_REACHED, "the save ran out of time")
            continue
        try:
            copied_count += _copy_if_unsaved(paths, name, live.logs[name])
        except Exception as error:  # any failure, so one log never stops the rest being saved
            record_unsaved(name, WhyUnsaved.COPY_FAILED, _reason(error))
    finished_at = UnixSeconds(time.time())
    return CompletedSave(finished_at, copied_count, tuple(unsaved), live.unread_paths)
