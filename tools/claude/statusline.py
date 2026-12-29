#!/usr/bin/env -S uv run --offline --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Print the Claude Code status line: location and git state on the left, and on the right the
model and its window size, the context used, and how much of the subscription's 5-hour and 7-day
limits is left and when each resets. On the work laptop the right starts with where the Vertex AI
switch has put sessions: "Vertex AI until <time>", "subscription until <time>" while a hold lasts, or
"switch failed", and with none of those, nothing. A session cc-vertex started, or one in a repo
PRIVATE_VERTEX_ONLY_REPOS lists, runs on Vertex AI whatever this shows.

Each run also runs the Vertex AI switch (provider_switch.py), which can rewrite the state file and
~/.claude/settings.json when sessions should move. It does nothing without
ANTHROPIC_VERTEX_PROJECT_ID, which only sessions cc.bash starts on the work laptop have.

The line starts with a warning when session logs are not being saved, and a run requests a save when
one is due (saved_logs/warning.py).

Run by Claude Code, which pipes the session's JSON to stdin and sets COLUMNS. To try it by hand
with a payload Claude Code sent, use the command under "The Claude Code status line" in
CONTRIBUTING.md.

The JSON's fields are described at https://code.claude.com/docs/en/statusline#full-json-schema.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from enum import Enum, StrEnum
from pathlib import Path

# Beside this file, which Python puts first on the import path when it runs a script
import provider_switch


class Colour(StrEnum):
    GREEN = "\033[32m"
    CYAN = "\033[36m"
    YELLOW = "\033[33m"
    RED = "\033[31m"
    # For what is read now and then, such as the window size and when a limit resets
    DIM = "\033[2m"


RESET = "\033[0m"
BRANCH_ICON = "\ue725"  # nf-dev-git_branch, as in tools/tmux/config/gitmux.conf
# Followed by two spaces, because Rex draws this glyph wider than one cell and covers a single space
FOLDER_ICON = "\uf07b"  # nf-fa-folder

# Claude Code indents the status line by 2 columns and cuts it off with "…" past COLUMNS - 4
EDGE_MARGIN = 4
# Between groups such as the location and the branch, or two usage windows. Groups such as
# "80% 2:50am" hold spaces of their own, so a space alone would not show where one ends.
GROUP_SEPARATOR = " · "
# Each git call normally takes about 20 ms. Four calls at this limit still finish inside the
# 5-second refresh, after which Claude Code cancels the run and starts another.
GIT_TIMEOUT_S = 1
LOG_WARNING_LENGTH = 80

# The context count's colour follows the tokens used: yellow from 125k and red from 250k, where
# measured long-context quality stops being near its best and then clearly drops. Quality follows
# the token count, not the share of the window, so the thresholds only shrink to half and three
# quarters of a window too small to reach them, which still warns before the window fills.
CONTEXT_YELLOW_K = 125
CONTEXT_RED_K = 250


# A rate limit window is coloured by the use it is on pace to reach by its reset: yellow from 80%,
# red from 100%. Before a tenth of the window has passed, a projection from so little time swings
# too much to trust, so it projects as if a tenth had passed. That never warns falsely, since a pace
# that reaches 80% from a tenth of the window is at least as fast, and the colour never jumps up as
# time passes with no new use. A window with no reset time is coloured by its use so far.
USAGE_YELLOW_PERCENT = 80
USAGE_RED_PERCENT = 100
MIN_ELAPSED_TO_PROJECT = 0.1

# Nerd Font batteries by tenths of the limit left, from md-battery_outline when nothing is left
# through md-battery_10 to md-battery_90, then md-battery when the whole limit is left. They are
# narrow, so one space follows, unlike the wider folder icon.
BATTERY_ICONS = ("\U000f008e", *(chr(0xF0079 + tenths) for tenths in range(1, 10)), "\U000f0079")
# Spelled out rather than taken from strftime, which follows the system locale
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class WindowKind(Enum):
    """The rate limit windows Claude Code reports for a claude.ai subscription, in display order."""

    FIVE_HOUR = ("five_hour", 5 * 3600, False)
    SEVEN_DAY = ("seven_day", 7 * 24 * 3600, True)

    def __init__(self, key: str, length_s: int, shows_weekday: bool) -> None:
        self.key = key
        self.length_s = length_s
        # The weekly reset always names its day, even today, and the 5-hour one never does, so the
        # two can be told apart without labels
        self.shows_weekday = shows_weekday


@dataclass(frozen=True)
class ContextUsage:
    used_k: int
    window_k: int


@dataclass(frozen=True)
class UsageWindow:
    """How much of one of the subscription's rate limits is used, and when it resets."""

    kind: WindowKind
    used_percent: float
    resets_at: float | None  # Unix seconds


@dataclass(frozen=True)
class Session:
    model_name: str
    directory: str
    context: ContextUsage
    usage: tuple[UsageWindow, ...]  # only the windows Claude Code reported, in WindowKind order
    transcript: Path | None = None  # where Claude Code writes this session's log


@dataclass(frozen=True)
class Checkout:
    """Where the session is and what git says about it. Counts of 0 are shown as nothing."""

    location: str
    branch: str | None  # None on a detached HEAD or outside a repo
    behind: int
    ahead: int
    insertions: int
    deletions: int


@dataclass(frozen=True)
class Segment:
    text: str
    colour: Colour | None = None


@dataclass(frozen=True)
class StatusLine:
    left: list[Segment]
    right: list[Segment]


def _field(data: object, *keys: str) -> object:
    """The value at a path of keys, or None where any key along it is missing."""
    for key in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def _text(value: object, default: str) -> str:
    return value if isinstance(value, str) else default


def _number_or_none(value: object) -> float | None:
    """A finite number, or None for anything else, including the NaN and Infinity json.loads reads."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value if math.isfinite(value) else None


def _share(value: object) -> float | None:
    """A percentage used, which can pass 100 but is never below 0."""
    number = _number_or_none(value)
    return None if number is None else max(number, 0)


def _time_or_none(value: object) -> float | None:
    """Unix seconds that any time zone can show as a date, or None, as for a time in milliseconds."""
    seconds = _number_or_none(value)
    if seconds is None:
        return None
    try:
        year = datetime.fromtimestamp(seconds, UTC).year
    except OverflowError, OSError, ValueError:
        return None
    # A year away from both ends of datetime's range, so no zone's offset pushes it past either
    return seconds if datetime.min.year < year < datetime.max.year else None


def _number(value: object, default: float) -> float:
    number = _number_or_none(value)
    return default if number is None else number


def _round(value: float) -> int:
    """Round half away from zero, so 0.5 rounds up, rather than Python's half to even."""
    return int(math.copysign(math.floor(abs(value) + 0.5), value))


def parse_session(raw: str) -> Session:
    data = json.loads(raw)
    window = _number(_field(data, "context_window", "context_window_size"), 200_000)
    # The count comes from used_percentage on purpose, not from adding up current_usage (4d9bc91b).
    # During a Claude Code autocompact bug the sum ran past the window, while used_percentage is
    # capped at 100. A whole-number percentage makes the count move in steps of a hundredth of the
    # window, so a 1M window shows 110K for 109,324 tokens.
    used_percentage = min(_share(_field(data, "context_window", "used_percentage")) or 0, 100)
    directory = _field(data, "workspace", "current_dir") or _field(data, "cwd")
    # rate_limits comes only for claude.ai subscribers, after the session's first response, and
    # each window can be absent on its own
    usage = []
    for kind in WindowKind:
        used = _share(_field(data, "rate_limits", kind.key, "used_percentage"))
        if used is not None:
            resets_at = _time_or_none(_field(data, "rate_limits", kind.key, "resets_at"))
            usage.append(UsageWindow(kind, used, resets_at))
    transcript = _field(data, "transcript_path")
    return Session(
        model_name=_text(
            _field(data, "model", "display_name"), _text(_field(data, "model", "id"), "claude")
        ),
        directory=_text(directory, "."),
        context=ContextUsage(
            used_k=_round(window / 100_000 * used_percentage), window_k=_round(window / 1000)
        ),
        usage=tuple(usage),
        transcript=Path(transcript) if isinstance(transcript, str) else None,
    )


def _git(directory: str, *args: str) -> str | None:
    """git's stdout, or None when git fails, is missing or takes longer than GIT_TIMEOUT_S."""
    try:
        result = subprocess.run(
            ["git", "-C", directory, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=GIT_TIMEOUT_S,
        )
    except OSError:
        return None
    except subprocess.TimeoutExpired:
        # Claude Code logs a status line's stderr under `claude --debug`. Without this line a slow
        # git would look the same as a branch with no upstream.
        print(
            f"statusline: git {' '.join(args)} timed out after {GIT_TIMEOUT_S:g}s", file=sys.stderr
        )
        return None
    return result.stdout if result.returncode == 0 else None


def _basename(path: str) -> str:
    """The last part of a path, as the `basename` command gives it."""
    stripped = path.rstrip("/")
    return os.path.basename(stripped) if stripped else ("/" if path else "")


def _count(pattern: str, text: str) -> int:
    match = re.search(pattern, text)
    return int(match[1]) if match else 0


def read_checkout(directory: str) -> Checkout:
    # The checkout root's name plus the path below it, so a linked worktree shows its own directory.
    # git computes the prefix itself, which stays right when the directory reaches the checkout
    # through a symlink.
    toplevel = _git(directory, "rev-parse", "--show-toplevel", "--show-prefix")
    if toplevel is None:
        location = _basename(directory)
    else:
        root, _, rest = toplevel.partition("\n")
        prefix = rest.split("\n", 1)[0].removesuffix("/")
        location = _basename(root) + (f"/{prefix}" if prefix else "")

    # Empty on a detached HEAD or outside a repo
    branch = (_git(directory, "branch", "--show-current") or "").strip() or None

    # Commits behind and ahead of the upstream as of the last fetch, then the lines inserted and
    # deleted by staged and unstaged changes against HEAD. git gives nothing here without an
    # upstream or a first commit. diff-index, unlike `git diff HEAD`, never refreshes the index, so
    # it never takes .git/index.lock from a commit running at the same moment.
    divergence = (
        _git(directory, "rev-list", "--left-right", "--count", "@{upstream}...HEAD") or ""
    ).split()
    shortstat = _git(directory, "diff-index", "--shortstat", "HEAD") or ""
    behind, ahead = (int(divergence[0]), int(divergence[1])) if len(divergence) == 2 else (0, 0)

    return Checkout(
        location=location,
        branch=branch,
        behind=behind,
        ahead=ahead,
        insertions=_count(r" (\d+) insertions?\(\+\)", shortstat),
        deletions=_count(r" (\d+) deletions?\(-\)", shortstat),
    )


def _counted(count: int, symbol: str) -> str:
    return f"{symbol}{count}" if count > 0 else ""


def _git_segments(checkout: Checkout) -> list[Segment]:
    """The branch and the counts after it, or the counts alone on a detached HEAD."""
    segments = [Segment(f"{BRANCH_ICON} {checkout.branch}")] if checkout.branch else []
    stats = [
        (_counted(checkout.behind, "↓") + _counted(checkout.ahead, "↑"), Colour.CYAN),
        (_counted(checkout.insertions, "+"), Colour.GREEN),
        (_counted(checkout.deletions, "-"), Colour.RED),
    ]
    for text, colour in stats:
        if text:
            if segments:
                segments.append(Segment(" "))
            segments.append(Segment(text, colour))
    return segments


def _tokens(thousands: int) -> str:
    """A token count given in thousands, as 270K, or as 1M or 1.5M from a million up."""
    if thousands < 1000:
        return f"{thousands}K"
    millions = _round(thousands / 100) / 10
    return f"{millions:g}M"


def _context_colour(context: ContextUsage) -> Colour | None:
    yellow_k = min(context.window_k // 2, CONTEXT_YELLOW_K)
    red_k = min(context.window_k * 3 // 4, CONTEXT_RED_K)
    if context.used_k >= red_k:
        return Colour.RED
    if context.used_k >= yellow_k:
        return Colour.YELLOW
    return None


def _usage_colour(window: UsageWindow, now: float) -> Colour | None:
    used = window.used_percent
    projected = used
    if window.resets_at is not None:
        length_s = window.kind.length_s
        started_at = window.resets_at - length_s
        elapsed = min(max((now - started_at) / length_s, MIN_ELAPSED_TO_PROJECT), 1.0)
        projected = used / elapsed
    assert projected >= used, f"projected {projected}% is below the {used}% already used"
    if projected >= USAGE_RED_PERCENT:
        return Colour.RED
    if projected >= USAGE_YELLOW_PERCENT:
        return Colour.YELLOW
    return None


def _battery(remaining_percent: int) -> str:
    """The battery icon nearest to the share of the limit left."""
    tenths = _round(remaining_percent / 10)
    assert 0 <= tenths < len(BATTERY_ICONS), f"no battery for {remaining_percent}% left"
    return BATTERY_ICONS[tenths]


def _reset_time(window: UsageWindow, zone: tzinfo | None) -> str:
    """When the window resets on a 12-hour clock, such as 2:50am or Mon 8am, or "" if unknown."""
    if window.resets_at is None:
        return ""
    resets = datetime.fromtimestamp(window.resets_at, zone)
    hour = resets.hour % 12 or 12
    minutes = f":{resets.minute:02d}" if resets.minute else ""
    clock = f"{hour}{minutes}{'am' if resets.hour < 12 else 'pm'}"
    return f"{WEEKDAYS[resets.weekday()]} {clock}" if window.kind.shows_weekday else clock


def _usage_window_segments(window: UsageWindow, now: float, zone: tzinfo | None) -> list[Segment]:
    """The battery and share left in the window's colour, then its reset time, dim even when the
    window is coloured, so a warning colour falls only on the number."""
    # Usage beyond the limit shows as nothing left
    remaining = min(max(_round(100 - window.used_percent), 0), 100)
    segments = [Segment(f"{_battery(remaining)} {remaining}%", _usage_colour(window, now))]
    reset_time = _reset_time(window, zone)
    if reset_time:
        segments.append(Segment(f" {reset_time}", Colour.DIM))
    return segments


def _usage_segments(
    usage: tuple[UsageWindow, ...], now: float, zone: tzinfo | None
) -> list[Segment]:
    segments = []
    for window in usage:
        # Claude Code drops a window once it resets, and so does this between its refreshes
        if window.resets_at is not None and window.resets_at <= now:
            continue
        segments += [Segment(GROUP_SEPARATOR), *_usage_window_segments(window, now, zone)]
    return segments


def _provider_segments(
    vertex_until: float | None,
    switch_failed: bool,
    held_until: float | None,
    now: float,
    zone: tzinfo | None,
) -> list[Segment]:
    """Where the switch has put sessions, and until when: Vertex AI, a hold on the subscription, or
    a failed switch. Nothing while they use the subscription with no hold."""
    if switch_failed:
        return [Segment("switch failed", Colour.RED), Segment(GROUP_SEPARATOR)]
    if held_until is not None and held_until > now:
        return [
            Segment("subscription", Colour.YELLOW),
            Segment(f" until {provider_switch.clock(held_until, now, zone)}", Colour.DIM),
            Segment(GROUP_SEPARATOR),
        ]
    if vertex_until is None:
        return []
    return [
        Segment("Vertex AI", Colour.YELLOW),
        Segment(f" until {provider_switch.clock(vertex_until, now, zone)}", Colour.DIM),
        Segment(GROUP_SEPARATOR),
    ]


def compose_line(
    session: Session,
    checkout: Checkout,
    now: float,
    zone: tzinfo | None,
    vertex_until: float | None = None,
    switch_failed: bool = False,
    held_until: float | None = None,
    log_warning: str | None = None,
) -> StatusLine:
    """The line's segments. `zone` sets the time zone reset times are shown in: None is local.
    `vertex_until` is when sessions move back from Vertex AI, or None while on the subscription.
    `log_warning` comes first, where a pane too narrow for the line still shows it."""
    left = [Segment(log_warning, Colour.RED), Segment(GROUP_SEPARATOR)] if log_warning else []
    left.append(Segment(f"{FOLDER_ICON}  {checkout.location}"))
    git_segments = _git_segments(checkout)
    if git_segments:
        left += [Segment(GROUP_SEPARATOR), *git_segments]

    context = session.context
    right = [
        *_provider_segments(vertex_until, switch_failed, held_until, now, zone),
        Segment(session.model_name),
        Segment(f" {_tokens(context.window_k)}", Colour.DIM),
        Segment(GROUP_SEPARATOR),
        Segment(_tokens(context.used_k), _context_colour(context)),
        *_usage_segments(session.usage, now, zone),
    ]
    return StatusLine(left=left, right=right)


def width(segments: list[Segment]) -> int:
    """Characters taken, which colour codes do not add to. Each glyph counts as one, and the folder
    icon, which Rex draws wider, covers one of the two spaces after it."""
    return sum(len(segment.text) for segment in segments)


def gap(line: StatusLine, columns: int | None) -> int:
    """Spaces between the sides: enough to put the right side at the edge, or one if it won't fit."""
    if columns is None:
        return 1
    free = columns - EDGE_MARGIN - width(line.left) - width(line.right)
    return max(free, 1)


def _render(segments: list[Segment]) -> str:
    return "".join(
        f"{segment.colour}{segment.text}{RESET}" if segment.colour else segment.text
        for segment in segments
    )


def render(line: StatusLine, columns: int | None) -> str:
    return _render(line.left) + " " * gap(line, columns) + _render(line.right)


def parse_columns(value: str | None) -> int | None:
    return int(value) if value is not None and re.fullmatch(r"[0-9]+", value) else None


def tick_provider(session: Session, now: float) -> tuple[float | None, float | None, bool]:
    """Move sessions between the subscription and Vertex AI as the switch's state says. Returns when
    sessions move back from Vertex AI (None while on the subscription), when a hold on the
    subscription ends (None without one), and whether the switch failed. A failure shows on the
    line, which has nowhere else to report it, and the line still renders."""
    windows = {
        w.kind.key: provider_switch.UsageSeen(w.used_percent, w.resets_at) for w in session.usage
    }
    try:
        switch = provider_switch.tick(
            now, windows, provider_switch.Paths.under(Path.home()), os.environ
        )
    except Exception:  # any failure, so the line renders whatever went wrong
        return None, None, True
    if isinstance(switch, provider_switch.OnVertex):
        return switch.until, None, False
    return None, switch.held_until, False


def _shorten(text: str) -> str:
    """One line, cut to a length that leaves room for the rest of the status line."""
    line = " ".join(text.split())
    return line if len(line) <= LOG_WARNING_LENGTH else f"{line[: LOG_WARNING_LENGTH - 1]}…"


def request_log_save_and_warn(session: Session) -> str | None:
    """Request a save of session logs if one is due, and return what to warn about: the most serious
    warning, and how many more there are. The import is here so that a broken log script costs only
    this warning."""
    try:
        from saved_logs import warning as log_warning

        warnings = log_warning.request_save_and_warn(session.transcript, Path.home(), time.time)
        if not warnings:
            return None
        first = _shorten(log_warning.warning_text(warnings[0], None))
        return first if len(warnings) == 1 else f"{first} +{len(warnings) - 1} more"
    except Exception as error:  # any failure, so the line renders whatever went wrong
        return _shorten(f"log check failed: {type(error).__name__}: {error}")


def main() -> None:
    session = parse_session(sys.stdin.read())
    now = time.time()
    vertex_until, held_until, switch_failed = tick_provider(session, now)
    line = compose_line(
        session,
        read_checkout(session.directory),
        now,
        None,
        vertex_until,
        switch_failed,
        held_until,
        request_log_save_and_warn(session),
    )
    print(render(line, parse_columns(os.environ.get("COLUMNS"))))


if __name__ == "__main__":
    main()
