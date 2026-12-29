"""Copies the logs that changed, deciding what to do with each from its copy, never the live log."""

from __future__ import annotations

import filecmp
import os
import re
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import assert_never

from saved_logs.last_save import (
    CompletedSave,
    LastSave,
    LogName,
    LogPaths,
    LostLog,
    UnreadablePath,
    UnsavedLog,
    WhyUnsaved,
)
from saved_logs.state_file import UnixSeconds

COPY_LIMIT_S = 20  # one log
COPYING_LIMIT_S = 90  # after this, a save starts no more copies
CHUNK_BYTES = 1 << 20
LOST_LOGS_KEPT = 50
SESSION_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")

# Notes the step a save is on for as long as it runs, so the next save knows what ended this one
NoteStep = Callable[[str], AbstractContextManager[None]]


@dataclass(frozen=True)
class LogStamp:
    size_bytes: int
    modified_ns: int


@dataclass(frozen=True)
class LiveLogs:
    logs: Mapping[LogName, LogStamp]
    unreadable_paths: tuple[UnreadablePath, ...]
    linked_folders: tuple[str, ...]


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
class AlreadySaved:
    pass


@dataclass(frozen=True)
class Copied:
    pass


@dataclass(frozen=True)
class KeptFuller:
    """The live log is empty or cut short, so the saved copy stays."""


@dataclass(frozen=True)
class Gone:
    """The live log was deleted or moved after it was listed."""


@dataclass(frozen=True)
class NotSaved:
    why: WhyUnsaved
    detail: str


LogOutcome = AlreadySaved | Copied | KeptFuller | Gone | NotSaved


def _reason(error: BaseException) -> str:
    """What went wrong with one log or folder. The record already names it."""
    match error:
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
    unreadable: list[UnreadablePath] = []
    linked: list[str] = []

    def report(path: Path, reason: str) -> None:
        unreadable.append(UnreadablePath(str(path.relative_to(live)), reason))

    def not_listed(error: OSError) -> None:
        if not isinstance(error, FileNotFoundError):
            report(Path(error.filename), _reason(error))

    for folder, folders, files in os.walk(live, onerror=not_listed):
        for name in folders:
            if (Path(folder) / name).is_symlink():
                linked.append(str((Path(folder) / name).relative_to(live)))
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
    return LiveLogs(logs, tuple(unreadable), tuple(linked))


def _saved_stamp(saved: Path) -> LogStamp | None:
    """The saved copy's stamp, or None only when there is no copy. Any other failure to look raises,
    because a copy that could not be read must not be taken for a missing one."""
    try:
        found = os.stat(saved)
    except FileNotFoundError:
        return None
    return LogStamp(found.st_size, found.st_mtime_ns)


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


def _discard(partial: Path) -> None:
    """Remove a temporary copy. A copy takes a locked log's lock with it, and a locked file can be
    neither removed nor renamed."""
    _unlock(partial)
    partial.unlink(missing_ok=True)


def _unlock(partial: Path) -> None:
    if sys.platform == "darwin" and partial.exists():
        os.chflags(partial, 0)


def discard_leftovers(saved: Path) -> None:
    """Remove the temporary copies of saves that were ended. One that will not go is left for the
    next save to try."""
    for partial in saved.glob(".partial*"):
        try:
            _discard(partial)
        except OSError:
            continue


def copy_file(live: Path, partial: Path) -> Copied | Gone | NotSaved:
    """Copy a log with its modified time. On macOS, -c makes the copy share the live file's disk
    space until Claude Code deletes the live one; Linux's cp has no -c."""
    _discard(partial)
    flags = "-cp" if sys.platform == "darwin" else "-p"
    try:
        done = subprocess.run(
            ["/bin/cp", flags, str(live), str(partial)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=COPY_LIMIT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        why = f"the copy took longer than {COPY_LIMIT_S} seconds"
        return NotSaved(WhyUnsaved.COPY_FAILED, why)
    if done.returncode != 0:
        if not live.exists():
            return Gone()
        # cp prints "cp: <path>: <what went wrong>"
        why = f"cp failed: {done.stderr.strip().rpartition(': ')[2]}"
        return NotSaved(WhyUnsaved.COPY_FAILED, why)
    _unlock(partial)
    return Copied()


def _set_aside(saved: Path, stamp: LogStamp) -> NotSaved | None:
    """Keep the saved copy under a name of its own, or say why it could not be."""
    aside = saved.with_name(f"{saved.name}.before-{stamp.modified_ns}")
    if not aside.exists():
        os.replace(saved, aside)
    elif not filecmp.cmp(saved, aside, shallow=False):
        why = f"{aside.name} already holds another version"
        return NotSaved(WhyUnsaved.COPY_FAILED, why)
    return None


def _is_saved(paths: LogPaths, name: LogName, live_stamp: LogStamp) -> bool:
    return _saved_stamp(_below(paths.saved, name)) == live_stamp


def _copy_changed(paths: LogPaths, name: LogName) -> LogOutcome:
    live, saved = _below(paths.live, name), _below(paths.saved, name)
    saved_stamp = _saved_stamp(saved)
    copied = copy_file(live, paths.partial)
    if not isinstance(copied, Copied):
        return copied
    if saved_stamp is None:
        saved.parent.mkdir(parents=True, exist_ok=True)
        os.replace(paths.partial, saved)
        return Copied()
    # Decided from the copy, never the live log, which Claude Code can change at any moment
    kind = kind_of(name)
    step = choose_step(kind, compare_contents(paths.partial, saved))
    match step:
        case SaveStep.KEEP_SAVED:
            return KeptFuller()
        case SaveStep.SET_SAVED_ASIDE:
            refused = _set_aside(saved, saved_stamp)
            if refused is not None:
                return refused
        case SaveStep.REPLACE_SAVED:
            copied_size = paths.partial.stat().st_size
            assert kind is LogKind.REWRITTEN_IN_PLACE or copied_size >= saved_stamp.size_bytes, (
                f"a copy of {copied_size} bytes is shorter than the {saved_stamp.size_bytes} saved"
            )
        case _:
            assert_never(step)
    os.replace(paths.partial, saved)
    return Copied()


def save_log(paths: LogPaths, name: LogName, live_stamp: LogStamp, note: NoteStep) -> LogOutcome:
    try:
        if _is_saved(paths, name, live_stamp):
            return AlreadySaved()
        with note(name):
            try:
                return _copy_changed(paths, name)
            finally:
                _discard(paths.partial)
    except Exception as error:  # any failure, so one log never stops the rest being saved
        return NotSaved(WhyUnsaved.COPY_FAILED, _reason(error))


def _is_gone(live: Path, name: LogName) -> bool:
    """Whether nothing is at the log's own path, which a folder that cannot be read does not show."""
    try:
        os.lstat(_below(live, name))
    except FileNotFoundError, NotADirectoryError:
        return True
    except OSError:
        return False
    return False


def _live_elsewhere(live: Path, name: LogName) -> LogName | None:
    """Where a session's log is now, when Claude Code moved the session to another project folder,
    as it does when one enters or leaves a worktree."""
    project, _, below = name.partition("/")
    if not SESSION_ID.match(below) or not live.is_dir():
        return None
    for folder in live.iterdir():
        if folder.name != project and (folder / below).exists():
            return LogName(f"{folder.name}/{below}")
    return None


def _follow_moves(live: Path, last: LastSave) -> dict[LogName, UnsavedLog]:
    """What the last save could not save, under each log's name now."""
    unsaved: dict[LogName, UnsavedLog] = {}
    for earlier in last.unsaved_logs if isinstance(last, CompletedSave) else ():
        moved = _live_elsewhere(live, earlier.log) if _is_gone(live, earlier.log) else None
        name = moved or earlier.log
        unsaved[name] = replace(earlier, log=name)
    return unsaved


def save_logs(
    paths: LogPaths, last: LastSave, being_saved_when_ended: frozenset[LogName], note: NoteStep
) -> Iterator[CompletedSave]:
    """Save every log, yielding what to record: once the healthy logs are done, and again after each
    suspect. A suspect failed last time or ended a save, so trying it can end this one, and by then
    everything else is saved and recorded."""
    paths.saved.mkdir(parents=True, exist_ok=True)
    paths.saved.chmod(0o700)
    discard_leftovers(paths.saved)
    started = time.monotonic()
    now = UnixSeconds(time.time())
    with note("the list of logs"):
        live = list_live_logs(paths.live)
        earlier = _follow_moves(paths.live, last)
    outcomes: dict[LogName, LogOutcome] = {}

    def save_or_run_out(name: LogName) -> LogOutcome:
        if time.monotonic() - started < COPYING_LIMIT_S:
            return save_log(paths, name, live.logs[name], note)
        try:
            saved = _is_saved(paths, name, live.logs[name])
        except OSError as error:
            return NotSaved(WhyUnsaved.COPY_FAILED, _reason(error))
        ran_out = NotSaved(WhyUnsaved.NOT_REACHED, "the save ran out of time")
        return AlreadySaved() if saved else ran_out

    def unsaved_since(name: LogName) -> UnixSeconds:
        return earlier[name].unsaved_since if name in earlier else now

    def lost_since_the_last_save() -> Iterator[LostLog]:
        for name, unsaved in earlier.items():
            if name not in live.logs and _is_gone(paths.live, name):
                yield LostLog(name, unsaved.unsaved_since, now, unsaved.detail)
        for name, outcome in outcomes.items():
            of_a_session = SESSION_ID.match(name.partition("/")[2]) is not None
            matters = isinstance(outcome, Gone) and (name in earlier or of_a_session)
            if matters and _live_elsewhere(paths.live, name) is None:
                why = earlier[name].detail if name in earlier else "deleted before its copy"
                yield LostLog(name, unsaved_since(name), now, why)

    def result() -> CompletedSave:
        unsaved = [
            UnsavedLog(name, unsaved_since(name), outcome.why, outcome.detail)
            for name, outcome in outcomes.items()
            if isinstance(outcome, NotSaved)
        ]
        unsaved += [
            unsaved
            for name, unsaved in earlier.items()
            if name not in live.logs and not _is_gone(paths.live, name)
        ]
        lost_before = last.lost_logs if isinstance(last, CompletedSave) else ()
        return CompletedSave(
            finished_at=UnixSeconds(time.time()),
            copied_count=sum(isinstance(outcome, Copied) for outcome in outcomes.values()),
            kept_fuller=tuple(n for n, o in outcomes.items() if isinstance(o, KeptFuller)),
            unsaved_logs=tuple(unsaved),
            lost_logs=(*lost_before, *lost_since_the_last_save())[-LOST_LOGS_KEPT:],
            unreadable_paths=live.unreadable_paths,
            linked_folders=live.linked_folders,
        )

    failed = {name for name, u in earlier.items() if u.why is not WhyUnsaved.NOT_REACHED}
    suspects = sorted((failed | being_saved_when_ended) & live.logs.keys())
    for name in sorted(live.logs.keys() - set(suspects)):
        outcomes[name] = save_or_run_out(name)
    for name in suspects:
        if name in being_saved_when_ended:
            ended = "a save was ended while working on it"
            outcomes[name] = NotSaved(WhyUnsaved.ENDED_A_SAVE, ended)
        else:
            outcomes[name] = NotSaved(earlier[name].why, earlier[name].detail)
    yield result()
    for name in suspects:
        outcome = save_or_run_out(name)
        if isinstance(outcome, NotSaved) and outcome.why is WhyUnsaved.NOT_REACHED:
            continue  # what stopped it earlier says more
        outcomes[name] = outcome
        yield result()
