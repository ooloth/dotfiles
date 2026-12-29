"""Requests saves from the status line, and decides when it warns that session logs are not saved.

A save that never runs writes nothing, so the record of the last one cannot say that saving has
stopped. The status line therefore requests a save itself whenever the last completed one is old,
and takes silence as the sign. Every terminal session runs the status line, and they share one
record of the last request.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, tzinfo
from enum import Enum, auto
from pathlib import Path
from typing import assert_never

from saved_logs import saving, state_file
from saved_logs.last_save import CompletedSave, LastSave, LogPaths, read_last_save
from saved_logs.state_file import UnixSeconds

REQUEST_EVERY_S = 5 * 60
EARLIER_UNANSWERED_TO_WARN = 2
OVERDUE_AFTER_S = 2 * 24 * 3600
# How far ahead of this session's clock a time another session wrote can be and still be believed
CLOCK_AHEAD_S = 60

assert saving.SETTLE_S + saving.LOCK_WAIT_S + saving.PROCESS_LIMIT_S < REQUEST_EVERY_S, (
    "a save that works could still be running at the next request, and look unanswered"
)


@dataclass(frozen=True)
class NeverRequested:
    pass


@dataclass(frozen=True)
class Requested:
    latest_requested_at: UnixSeconds
    earlier_unanswered_count: int  # requests in a row before this one with no completed save after


@dataclass(frozen=True)
class RequestFailed:
    reason: str


SaveRequest = NeverRequested | Requested | RequestFailed


class TranscriptPlace(Enum):
    """Where Claude Code says it writes this session's log."""

    NOT_GIVEN = auto()
    IN_LIVE_FOLDER = auto()
    ELSEWHERE = auto()


@dataclass(frozen=True)
class CheckFailed:
    reason: str


@dataclass(frozen=True)
class SavingStopped:
    last_completed_at: UnixSeconds


@dataclass(frozen=True)
class NoSaveOnRecord:
    """Requests go unanswered, and no completed save gives a day to show."""


@dataclass(frozen=True)
class LoggedElsewhere:
    pass


@dataclass(frozen=True)
class LogsOverdue:
    count: int
    unsaved_since: UnixSeconds  # the earliest


@dataclass(frozen=True)
class PathsUnreadable:
    count: int


LogWarning = (
    CheckFailed | SavingStopped | NoSaveOnRecord | LoggedElsewhere | LogsOverdue | PathsUnreadable
)


def _last_completed_at(now: UnixSeconds, last: LastSave) -> UnixSeconds | None:
    if not isinstance(last, CompletedSave) or last.finished_at > now + CLOCK_AHEAD_S:
        return None
    return last.finished_at


def _is_unanswered(request: Requested, last_completed_at: UnixSeconds | None) -> bool:
    return last_completed_at is None or last_completed_at < request.latest_requested_at


def next_request(
    now: UnixSeconds, last: LastSave, previous: NeverRequested | Requested
) -> Requested | None:
    """The request to make now, or None while the last completed save or request is recent."""
    last_completed_at = _last_completed_at(now, last)
    if last_completed_at is not None and now - last_completed_at < REQUEST_EVERY_S:
        return None
    match previous:
        case NeverRequested():
            return Requested(now, 0)
        case Requested(latest_requested_at=at, earlier_unanswered_count=earlier):
            if -CLOCK_AHEAD_S <= now - at < REQUEST_EVERY_S:
                return None
            # However old it is, since a Mac may be used only for a few minutes at a time
            unanswered = _is_unanswered(previous, last_completed_at)
            return Requested(now, earlier + 1 if unanswered else 0)
        case _:
            assert_never(previous)


def saving_has_stopped(now: UnixSeconds, last: LastSave, request: SaveRequest) -> bool:
    return (
        isinstance(request, Requested)
        and request.earlier_unanswered_count >= EARLIER_UNANSWERED_TO_WARN
        and _is_unanswered(request, _last_completed_at(now, last))
    )


def choose_warnings(
    now: UnixSeconds, transcript: TranscriptPlace, last: LastSave, request: SaveRequest
) -> tuple[LogWarning, ...]:
    """Every warning that applies, most serious first."""
    warnings: list[LogWarning] = []
    if isinstance(request, RequestFailed):
        warnings.append(CheckFailed(request.reason))
    if transcript is TranscriptPlace.NOT_GIVEN:
        warnings.append(CheckFailed("Claude Code named no transcript"))
    if saving_has_stopped(now, last, request):
        at = _last_completed_at(now, last)
        warnings.append(NoSaveOnRecord() if at is None else SavingStopped(at))
    if transcript is TranscriptPlace.ELSEWHERE:
        warnings.append(LoggedElsewhere())
    if isinstance(last, CompletedSave):
        # Judged when that save finished, so a Mac that slept does not warn before the next one
        overdue = [
            unsaved.unsaved_since
            for unsaved in last.unsaved_logs
            if last.finished_at - unsaved.unsaved_since >= OVERDUE_AFTER_S
        ]
        if overdue:
            warnings.append(LogsOverdue(len(overdue), min(overdue)))
        if last.unreadable_paths:
            warnings.append(PathsUnreadable(len(last.unreadable_paths)))
    return tuple(warnings)


def _day(at: UnixSeconds, zone: tzinfo | None) -> str:
    when = datetime.fromtimestamp(at, zone)
    return f"{when:%b} {when.day}"


def warning_text(warning: LogWarning, zone: tzinfo | None) -> str:
    match warning:
        case CheckFailed(reason=reason):
            return f"log check failed: {reason}"
        case SavingStopped(last_completed_at=at):
            return f"logs not saved since {_day(at, zone)}"
        case NoSaveOnRecord():
            return "no record of logs being saved"
        case LoggedElsewhere():
            return "logs written outside ~/.claude/projects"
        case LogsOverdue(count=count, unsaved_since=at):
            return f"{count} log{'' if count == 1 else 's'} unsaved since {_day(at, zone)}"
        case PathsUnreadable(count=count):
            return f"{count} log path{'' if count == 1 else 's'} unreadable"
        case _:
            assert_never(warning)


def place_of(transcript: Path | None, live: Path) -> TranscriptPlace:
    """Folders are compared by what they are, because a Mac's disk ignores case and either path can
    go through a link. A session's own folder may not be there yet, so each parent is tried."""
    if transcript is None:
        return TranscriptPlace.NOT_GIVEN
    if not live.exists():
        inside = transcript.is_relative_to(live)
    else:
        inside = any(
            parent.exists() and os.path.samefile(parent, live) for parent in transcript.parents
        )
    return TranscriptPlace.IN_LIVE_FOLDER if inside else TranscriptPlace.ELSEWHERE


def request_file(paths: LogPaths) -> Path:
    return paths.record.with_name("session-logs-request.json")


def read_request(path: Path) -> NeverRequested | Requested:
    """The last request any session made. One that cannot be read counts as none, which delays a
    warning by ten minutes at most."""
    try:
        data = state_file.mapping(json.loads(path.read_text()))
        return Requested(
            state_file.unix_seconds(data["latest_requested_at"]),
            int(state_file.number(data["earlier_unanswered_count"])),
        )
    except OSError, ValueError, KeyError, TypeError:
        return NeverRequested()


def _request_save(request: Requested, home: Path, path: Path) -> SaveRequest:
    """Write the request down, then start the save. One that could not be written starts nothing,
    because every session would start another on each refresh."""
    try:
        state_file.write_json(path, asdict(request))
        saving.start_save(home)
    except OSError as error:
        return RequestFailed(error.strerror or str(error))
    return request


def request_save_and_warn(
    transcript: Path | None, home: Path, clock: Callable[[], float]
) -> tuple[LogWarning, ...]:
    """Request a save if one is due, and return what to warn about. The clock is read after the
    files, so nothing another session wrote before then looks as if it came from the future."""
    paths = LogPaths.under(home)
    last = read_last_save(paths.record)
    request: SaveRequest = read_request(request_file(paths))
    now = UnixSeconds(clock())
    due = next_request(now, last, request)
    if due is not None:
        request = _request_save(due, home, request_file(paths))
    return choose_warnings(now, place_of(transcript, paths.live), last, request)
