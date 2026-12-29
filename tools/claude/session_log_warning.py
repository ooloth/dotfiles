"""Requests saves from the status line, and decides when it warns that session logs are not saved.

session_logs.py records how each save went. That record cannot say that saving has stopped, because
a save that never runs writes nothing. So the status line requests a save itself whenever the last
completed one is old, and takes silence as the sign: after several requests in a row with no
completed save, it warns. Every terminal session runs the status line, and they share one record of
the last request.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import assert_never

import session_logs
from session_logs import UnixSeconds

REQUEST_EVERY_S = 5 * 60
# A request made this long ago says nothing about saving now, since the Mac may have slept since
REQUEST_FORGOTTEN_AFTER_S = 3 * REQUEST_EVERY_S
EARLIER_UNANSWERED_TO_WARN = 2
OVERDUE_AFTER_S = 2 * 24 * 3600
# How far ahead of this session's clock a time another session wrote can be and still be believed
CLOCK_AHEAD_S = 60

assert (
    session_logs.SETTLE_S + session_logs.LOCK_WAIT_S + session_logs.PROCESS_LIMIT_S
    < REQUEST_EVERY_S
), "a save that works could still be running at the next request, and look unanswered"


@dataclass(frozen=True)
class NeverRequested:
    pass


@dataclass(frozen=True)
class Requested:
    latest_requested_at: UnixSeconds
    earlier_unanswered_count: int  # requests in a row before this one with no completed save after


@dataclass(frozen=True)
class RequestNotWritten:
    pass


SaveRequest = NeverRequested | Requested | RequestNotWritten


@dataclass(frozen=True)
class CheckFailed:
    pass


@dataclass(frozen=True)
class SavingStopped:
    last_completed_at: UnixSeconds


@dataclass(frozen=True)
class NoSaveOnRecord:
    """Requests go unanswered, and no completed save is recorded: none ever finished, or its record
    cannot be read."""


@dataclass(frozen=True)
class LoggedElsewhere:
    pass


@dataclass(frozen=True)
class PathsUnread:
    count: int


@dataclass(frozen=True)
class LogsOverdue:
    count: int
    unsaved_since: UnixSeconds


LogWarning = (
    CheckFailed | SavingStopped | NoSaveOnRecord | LoggedElsewhere | PathsUnread | LogsOverdue
)


def _last_completed_at(now: UnixSeconds, record: session_logs.SaveRecord) -> UnixSeconds | None:
    completed = record.last_completed
    if completed is None or completed.finished_at > now + CLOCK_AHEAD_S:
        return None
    return completed.finished_at


def _is_unanswered(request: Requested, last_completed_at: UnixSeconds | None) -> bool:
    return last_completed_at is None or last_completed_at < request.latest_requested_at


def next_request(
    now: UnixSeconds, record: session_logs.SaveRecord, previous: NeverRequested | Requested
) -> Requested | None:
    """The request to make now, or None while the last completed save or request is recent."""
    last_completed_at = _last_completed_at(now, record)
    if last_completed_at is not None and now - last_completed_at < REQUEST_EVERY_S:
        return None
    match previous:
        case NeverRequested():
            return Requested(now, 0)
        case Requested(latest_requested_at=at, earlier_unanswered_count=earlier):
            age = now - at
            if -CLOCK_AHEAD_S <= age < REQUEST_EVERY_S:
                return None
            still_counts = 0 <= age <= REQUEST_FORGOTTEN_AFTER_S
            if still_counts and _is_unanswered(previous, last_completed_at):
                return Requested(now, earlier + 1)
            return Requested(now, 0)
        case _:
            assert_never(previous)


def choose_warning(
    now: UnixSeconds,
    transcript: Path | None,
    live: Path,
    record: session_logs.SaveRecord,
    request: SaveRequest,
) -> LogWarning | None:
    """The most serious warning that applies, or None. `transcript` is where Claude Code says it
    writes this session's log, and None when it did not say."""
    if transcript is None or isinstance(request, RequestNotWritten):
        return CheckFailed()
    last_completed_at = _last_completed_at(now, record)
    if (
        isinstance(request, Requested)
        and request.earlier_unanswered_count >= EARLIER_UNANSWERED_TO_WARN
        and _is_unanswered(request, last_completed_at)
    ):
        if last_completed_at is None:
            return NoSaveOnRecord()
        return SavingStopped(last_completed_at)
    if not transcript.is_relative_to(live):
        return LoggedElsewhere()
    completed = record.last_completed
    if completed is None:
        return None
    if completed.unread_paths:
        return PathsUnread(len(completed.unread_paths))
    overdue = [
        unsaved.unsaved_since
        for unsaved in completed.unsaved_logs
        if now - unsaved.unsaved_since >= OVERDUE_AFTER_S
    ]
    return LogsOverdue(len(overdue), min(overdue)) if overdue else None


def _day(at: UnixSeconds, zone: tzinfo | None) -> str:
    when = datetime.fromtimestamp(at, zone)
    return f"{when:%b} {when.day}"


def warning_text(warning: LogWarning, zone: tzinfo | None) -> str:
    match warning:
        case CheckFailed():
            return "log check failed"
        case SavingStopped(last_completed_at=at):
            return f"logs not saved since {_day(at, zone)}"
        case NoSaveOnRecord():
            return "no record of logs being saved"
        case LoggedElsewhere():
            return "logs written outside ~/.claude/projects"
        case PathsUnread(count=count):
            return f"{count} log path{'' if count == 1 else 's'} unreadable"
        case LogsOverdue(count=count, unsaved_since=at):
            return f"{count} log{'' if count == 1 else 's'} unsaved since {_day(at, zone)}"
        case _:
            assert_never(warning)


def request_file(paths: session_logs.LogPaths) -> Path:
    return paths.record.with_name("session-logs-request.json")


def _read_request(path: Path) -> NeverRequested | Requested:
    """The last request any session made. One that cannot be read counts as none."""
    try:
        data = session_logs.mapping(json.loads(path.read_text()))
        return Requested(
            session_logs.unix_seconds(data["latest_requested_at"]),
            int(session_logs.number(data["earlier_unanswered_count"])),
        )
    except OSError, ValueError, KeyError, TypeError:
        return NeverRequested()


def _request_save(request: Requested, home: Path, path: Path) -> SaveRequest:
    """Write the request down, then start the save. One that could not be written starts nothing,
    because every session would start another on each refresh."""
    try:
        session_logs.write_json(path, asdict(request))
    except OSError:
        return RequestNotWritten()
    session_logs.start_save(home)
    return request


def check_logs(
    transcript: Path | None, home: Path, clock: Callable[[], float]
) -> LogWarning | None:
    """Request a save if one is due, and return what to warn about. The clock is read after the
    files, so nothing another session wrote before then looks as if it came from the future."""
    paths = session_logs.LogPaths.under(home)
    record = session_logs.read_record(paths.record)
    request: SaveRequest = _read_request(request_file(paths))
    now = UnixSeconds(clock())
    due = next_request(now, record, request)
    if due is not None:
        request = _request_save(due, home, request_file(paths))
    resolved = None if transcript is None else transcript.resolve()
    return choose_warning(now, resolved, paths.live.resolve(), record, request)
