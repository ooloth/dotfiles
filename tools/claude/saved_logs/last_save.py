"""How the last save of session logs went, and the text that describes it."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import NewType

from saved_logs.state_file import UnixSeconds, mapping, mappings, number, unix_seconds

# A log's path below the live folder, which is also its path below the saved one
LogName = NewType("LogName", str)


@dataclass(frozen=True)
class UnreadPath:
    path: str
    reason: str


# Each value is also what the record stores, so rewording one makes saved records unreadable
class WhyUnsaved(StrEnum):
    NOT_REACHED = "not_reached"
    COPY_FAILED = "copy_failed"


@dataclass(frozen=True)
class UnsavedLog:
    log: LogName
    unsaved_since: UnixSeconds
    why: WhyUnsaved
    detail: str


@dataclass(frozen=True)
class CompletedSave:
    finished_at: UnixSeconds
    copied_count: int
    unsaved_logs: tuple[UnsavedLog, ...] = ()
    unread_paths: tuple[UnreadPath, ...] = ()


@dataclass(frozen=True)
class SaveCrash:
    crashed_at: UnixSeconds
    reason: str


@dataclass(frozen=True)
class SaveRecord:
    last_completed: CompletedSave | None = None
    crash_since: SaveCrash | None = None


@dataclass(frozen=True)
class LogPaths:
    live: Path
    saved: Path
    lock: Path
    record: Path

    @classmethod
    def under(cls, home: Path) -> LogPaths:
        state = home / ".local" / "state" / "claude"
        return cls(
            live=home / ".claude" / "projects",
            saved=home / ".local" / "share" / "claude-sessions",
            lock=state / "session-logs.lock",
            record=state / "session-logs.json",
        )

    @property
    def partial(self) -> Path:
        """The one temporary copy, inside the saved folder so it is as private and can be renamed
        into place. Saves run one at a time, so they never share it."""
        return self.saved / ".partial"


def read_record(path: Path) -> SaveRecord:
    """How the last save went. A record that is missing or cannot be read counts as none."""
    try:
        return _parse_record(json.loads(path.read_text()))
    except OSError, ValueError, KeyError, TypeError:
        return SaveRecord()


def _parse_record(value: object) -> SaveRecord:
    data = mapping(value)
    completed, crash = data["last_completed"], data["crash_since"]
    return SaveRecord(
        last_completed=None if completed is None else _parse_completed(mapping(completed)),
        crash_since=None if crash is None else _parse_crash(mapping(crash)),
    )


def _parse_crash(data: Mapping[str, object]) -> SaveCrash:
    return SaveCrash(unix_seconds(data["crashed_at"]), str(data["reason"]))


def _parse_completed(data: Mapping[str, object]) -> CompletedSave:
    return CompletedSave(
        finished_at=unix_seconds(data["finished_at"]),
        copied_count=int(number(data["copied_count"])),
        unsaved_logs=tuple(
            UnsavedLog(
                LogName(str(u["log"])),
                unix_seconds(u["unsaved_since"]),
                WhyUnsaved(str(u["why"])),
                str(u["detail"]),
            )
            for u in mappings(data["unsaved_logs"])
        ),
        unread_paths=tuple(
            UnreadPath(str(p["path"]), str(p["reason"])) for p in mappings(data["unread_paths"])
        ),
    )


def _when(at: UnixSeconds) -> str:
    return f"{datetime.fromtimestamp(at):%b %d %H:%M}"


def describe(record: SaveRecord) -> str:
    completed, crash = record.last_completed, record.crash_since
    lines = [
        "No save has finished."
        if completed is None
        else f"Last save finished {_when(completed.finished_at)}: {completed.copied_count} copied."
    ]
    if crash is not None:
        lines.append(f"A save crashed {_when(crash.crashed_at)}: {crash.reason}")
    if completed is not None:
        lines += [
            f"Unsaved since {_when(u.unsaved_since)}: {u.log} ({u.detail})"
            for u in completed.unsaved_logs
        ]
        lines += [f"Not read: {p.path} ({p.reason})" for p in completed.unread_paths]
    return "\n".join(lines)
