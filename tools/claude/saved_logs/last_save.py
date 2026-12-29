"""How the last save of session logs went, and the text that describes it."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import NewType, assert_never

from saved_logs.state_file import UnixSeconds, items, mapping, number, unix_seconds

# A log's path below the live folder, which is also its path below the saved one
LogName = NewType("LogName", str)

ERROR_LINES_SHOWN = 20


@dataclass(frozen=True)
class UnreadablePath:
    path: str
    reason: str


# Each value is also what the record stores, so rewording one makes saved records unreadable
class WhyUnsaved(StrEnum):
    NOT_REACHED = "not_reached"
    COPY_FAILED = "copy_failed"
    ENDED_A_SAVE = "ended_a_save"


@dataclass(frozen=True)
class UnsavedLog:
    log: LogName
    unsaved_since: UnixSeconds
    why: WhyUnsaved
    detail: str


@dataclass(frozen=True)
class LostLog:
    """A log that was deleted before its latest content was saved."""

    log: LogName
    unsaved_since: UnixSeconds
    found_at: UnixSeconds
    last_failure: str


@dataclass(frozen=True)
class CompletedSave:
    finished_at: UnixSeconds
    copied_count: int
    kept_fuller: tuple[LogName, ...] = ()  # the live log is now shorter than its saved copy
    unsaved_logs: tuple[UnsavedLog, ...] = ()
    lost_logs: tuple[LostLog, ...] = ()
    unreadable_paths: tuple[UnreadablePath, ...] = ()
    linked_folders: tuple[str, ...] = ()  # skipped on purpose


@dataclass(frozen=True)
class NoSaveYet:
    pass


@dataclass(frozen=True)
class UnreadableRecord:
    reason: str


LastSave = NoSaveYet | UnreadableRecord | CompletedSave


@dataclass(frozen=True)
class LogPaths:
    live: Path
    saved: Path
    lock: Path
    record: Path
    unreadable_record: Path
    errors: Path

    @classmethod
    def under(cls, home: Path) -> LogPaths:
        state = home / ".local" / "state" / "claude"
        return cls(
            live=home / ".claude" / "projects",
            saved=home / ".local" / "share" / "claude-sessions",
            lock=state / "session-logs.lock",
            record=state / "session-logs.json",
            unreadable_record=state / "session-logs-unreadable.json",
            errors=state / "session-logs-errors.txt",
        )

    @property
    def partial(self) -> Path:
        """This save's temporary copy, inside the saved folder so it is as private and can be
        renamed into place."""
        return self.saved / f".partial-{os.getpid()}"


def read_last_save(path: Path) -> LastSave:
    try:
        return _parse_completed(mapping(json.loads(path.read_text())))
    except FileNotFoundError:
        return NoSaveYet()
    except (OSError, ValueError, KeyError, TypeError) as error:
        return UnreadableRecord(f"{type(error).__name__}: {error}")


def _parse_completed(data: Mapping[str, object]) -> CompletedSave:
    return CompletedSave(
        finished_at=unix_seconds(data["finished_at"]),
        copied_count=int(number(data["copied_count"])),
        kept_fuller=tuple(LogName(str(name)) for name in items(data["kept_fuller"])),
        unsaved_logs=tuple(
            UnsavedLog(
                LogName(str(unsaved["log"])),
                unix_seconds(unsaved["unsaved_since"]),
                WhyUnsaved(str(unsaved["why"])),
                str(unsaved["detail"]),
            )
            for unsaved in map(mapping, items(data["unsaved_logs"]))
        ),
        lost_logs=tuple(
            LostLog(
                LogName(str(lost["log"])),
                unix_seconds(lost["unsaved_since"]),
                unix_seconds(lost["found_at"]),
                str(lost["last_failure"]),
            )
            for lost in map(mapping, items(data["lost_logs"]))
        ),
        unreadable_paths=tuple(
            UnreadablePath(str(unreadable["path"]), str(unreadable["reason"]))
            for unreadable in map(mapping, items(data["unreadable_paths"]))
        ),
        linked_folders=tuple(str(folder) for folder in items(data["linked_folders"])),
    )


def read_recent_errors(path: Path) -> str:
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-ERROR_LINES_SHOWN:])


def when(at: UnixSeconds) -> str:
    return f"{datetime.fromtimestamp(at):%b %d %H:%M}"


def _ago(seconds: float) -> str:
    minutes = max(0, int(seconds // 60))
    for size, unit in ((24 * 60, "day"), (60, "hour"), (1, "minute")):
        if minutes >= size:
            count = minutes // size
            return f"{count} {unit}{'' if count == 1 else 's'} ago"
    return "just now"


def describe(last: LastSave, now: UnixSeconds) -> str:
    match last:
        case NoSaveYet():
            return "No save has finished."
        case UnreadableRecord(reason=reason):
            return f"The record of the last save cannot be read, and the next save replaces it: {reason}"
        case CompletedSave():
            finished = f"{when(last.finished_at)}, {_ago(now - last.finished_at)}"
            return "\n".join(
                [
                    f"Last save finished {finished}: {last.copied_count} copied.",
                    *(
                        f"Unsaved since {when(unsaved.unsaved_since)}: {unsaved.log}"
                        f" ({unsaved.detail})"
                        for unsaved in last.unsaved_logs
                    ),
                    *(
                        f"Not read: {unreadable.path} ({unreadable.reason})"
                        for unreadable in last.unreadable_paths
                    ),
                    *(
                        f"Lost, found {when(lost.found_at)}: {lost.log} (unsaved since"
                        f" {when(lost.unsaved_since)}: {lost.last_failure})"
                        for lost in last.lost_logs
                    ),
                    *(f"Kept the fuller saved copy of: {name}" for name in last.kept_fuller),
                    *(f"Linked folder, not copied: {folder}" for folder in last.linked_folders),
                ]
            )
        case _:
            assert_never(last)
