#!/usr/bin/env -S uv run --offline --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Keeps a copy of every Claude Code session's logs, so they can still be read after Claude Code
deletes its own.

Hooks in settings.json and the status line start a save in the background. Run by hand, this prints
how the last save went and what has gone wrong. tools/claude/README.md says what is copied and where.

Run with: tools/claude/session_logs.py [--save]
"""

from __future__ import annotations

import argparse
import sys
import time
from enum import Enum, auto
from pathlib import Path
from typing import assert_never

from saved_logs.last_save import LogPaths, describe, read_last_save, read_recent_errors
from saved_logs.saving import (
    AnotherSaveRunning,
    Failed,
    Finished,
    report_error,
    run_save,
    start_save,
)
from saved_logs.state_file import UnixSeconds
from saved_logs.warning import read_request, request_file, saving_has_stopped


class Action(Enum):
    REPORT = auto()
    SAVE = auto()
    START_SAVE = auto()


def parse_action(argv: list[str]) -> Action:
    parser = argparse.ArgumentParser(
        prog="session_logs.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument(
        "--save", action="store_true", help="save first; exits 1 when anything could not be saved"
    )
    flags.add_argument(
        "--hook", action="store_true", help="start a save in the background and return at once"
    )
    chosen = parser.parse_args(argv)
    if chosen.save:
        return Action.SAVE
    return Action.START_SAVE if chosen.hook else Action.REPORT


def report(paths: LogPaths) -> None:
    now, last = UnixSeconds(time.time()), read_last_save(paths.record)
    print(describe(last, now))
    if saving_has_stopped(now, last, read_request(request_file(paths))):
        print("Saving has stopped. To see why, run this again with --save.")
    errors = read_recent_errors(paths.errors)
    if errors:
        print(f"\nRecent errors:\n{errors}")


def save(paths: LogPaths) -> int:
    def say_waiting() -> None:
        if sys.stderr.isatty():
            print("Waiting for another save to finish.", file=sys.stderr)

    run = run_save(paths, say_waiting)
    match run:
        case Finished(completed=completed):
            print(describe(completed, UnixSeconds(time.time())))
            return 1 if completed.unsaved_logs or completed.unreadable_paths else 0
        case AnotherSaveRunning(waited_s=waited):
            report_error(
                f"other saves ran for all {waited:.0f} seconds this one waited, so it did not run"
            )
            return 1
        case Failed(reason=reason):
            report_error(f"the save failed: {reason}")
            return 1
        case _:
            assert_never(run)


def main(argv: list[str], home: Path) -> int:
    paths = LogPaths.under(home)
    action = parse_action(argv)
    match action:
        case Action.REPORT:
            report(paths)
            return 0
        case Action.SAVE:
            return save(paths)
        case Action.START_SAVE:
            try:
                start_save(home)
            except OSError as error:
                report_error(f"a save could not be started: {error}")
                return 1
            return 0
        case _:
            assert_never(action)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], Path.home()))
