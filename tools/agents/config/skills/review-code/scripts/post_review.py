#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Post a GitHub PR review, with optional inline comments, from a JSON file.

The review is read from a file rather than from shell arguments so that backticks, $(...) and
quotes in the text reach GitHub exactly as written. Write the file with an editor or the Write
tool, never a shell heredoc.

Usage:
  post_review.py <pr-number> <review.json> --repo OWNER/NAME [--post]

Review file:
  {
    "event": "APPROVE" | "REQUEST_CHANGES" | "COMMENT",
    "body": "Overall summary (may be empty only for APPROVE)",
    "commit_id": "<head SHA the review was made against>",      (optional)
    "comments": [                                                (optional)
      {"path": "src/app.py", "line": 42, "side": "RIGHT", "body": "..."}
    ]
  }

  line is the line number in the file (not a diff position). side is RIGHT (the PR's version,
  the default) or LEFT (the base version, for deleted lines).

Without --post it is a dry run: it validates the file and prints the exact payload that would be
sent, without posting. Only --post sends the review, so a permission rule can hold the post without
holding the dry run; the flag cannot be abbreviated. The dry run also notes on
stderr where the review's shape departs from the parts review-code's posting.md names: a body or
comment whose point takes more than two sentences before its first blank line, a bold heading
posting.md does not name, more prose than the stance, approach and prior reviews, a summary bullet
that does not end in its locations, an inline comment the "What the comments address:" list leaves
out or lists twice, an approval of a dependency update with nothing listed under its "Why it's safe
to merge:" heading, and an approval whose prose asks for a fix. The notes never block.

Both modes read the PR once with `gh pr view` first, and refuse a PR that has merged or closed,
since nobody can act on a review of it. The refusal says when it merged and who merged it, or when
it closed. A PR state the script does not know is refused too. On a PR a bot opened, such as
Dependabot's, both modes refuse a change request and inline comments, because a bot can neither read
a review nor push a fix. The refusal reads your access with `gh repo view`: findings are fixed on
the PR's branch when you can push to it, and go in a Comment's body when you cannot.
"""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, assert_never, get_args

Event = Literal["APPROVE", "REQUEST_CHANGES", "COMMENT"]
Side = Literal["LEFT", "RIGHT"]
EVENTS: tuple[str, ...] = get_args(Event)
SIDES: tuple[str, ...] = get_args(Side)


@dataclass(frozen=True)
class InlineComment:
    path: str
    line: int
    side: Side
    body: str


@dataclass(frozen=True)
class Review:
    event: Event
    body: str
    commit_id: str | None
    comments: tuple[InlineComment, ...]


def read_review_file(path: Path) -> Any:
    try:
        text = path.read_text()
    except OSError as e:
        raise SystemExit(f"Could not read review file {path}: {e.strerror}.") from None
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise SystemExit(f"Review file {path} is not valid JSON: {e}.") from None


def require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise SystemExit(f"{field} must be a non-empty string, got {value!r}.")
    return value


def parse_comment(raw: Any, index: int) -> InlineComment:
    field = f"comments[{index}]"
    if not isinstance(raw, dict):
        raise SystemExit(f"{field} must be an object, got {raw!r}.")
    line = raw.get("line")
    # bool is a subclass of int, so True would otherwise pass as line 1.
    if not isinstance(line, int) or isinstance(line, bool) or line < 1:
        raise SystemExit(f"{field}.line must be a positive integer, got {line!r}.")
    side = raw.get("side", "RIGHT")
    if side not in SIDES:
        raise SystemExit(f"{field}.side must be one of {', '.join(SIDES)}, got {side!r}.")
    return InlineComment(
        path=require_text(raw.get("path"), f"{field}.path"),
        line=line,
        side=side,
        body=require_text(raw.get("body"), f"{field}.body"),
    )


def parse_review(raw: Any) -> Review:
    if not isinstance(raw, dict):
        raise SystemExit(f"The review file must contain a JSON object, got {type(raw).__name__}.")
    event = raw.get("event")
    if event not in EVENTS:
        raise SystemExit(f"event must be one of {', '.join(EVENTS)}, got {event!r}.")
    body = raw.get("body", "")
    if not isinstance(body, str):
        raise SystemExit(f"body must be a string, got {body!r}.")
    if event != "APPROVE" and not body:
        raise SystemExit(f"A {event} review needs a non-empty body; GitHub rejects it otherwise.")
    commit_id = raw.get("commit_id")
    if commit_id is not None:
        commit_id = require_text(commit_id, "commit_id")
    comments = raw.get("comments", [])
    if not isinstance(comments, list):
        raise SystemExit(f"comments must be a list, got {comments!r}.")
    return Review(
        event=event,
        body=body,
        commit_id=commit_id,
        comments=tuple(parse_comment(c, i) for i, c in enumerate(comments)),
    )


def to_api_payload(review: Review) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "event": review.event,
        "body": review.body,
        "comments": [
            {"path": c.path, "line": c.line, "side": c.side, "body": c.body}
            for c in review.comments
        ],
    }
    if review.commit_id is not None:
        payload["commit_id"] = review.commit_id
    return payload


SENTENCE_BREAK = re.compile(r"[.?!]\s+\S")
# "e.g. this" is one sentence, not two.
ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e)\.", re.IGNORECASE)
# GitHub's web editor saves a blank line as CRLF, often after a trailing space.
BLANK_LINE = re.compile(r"\n[ \t\r]*\n")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\S")
CODE_BLOCK = re.compile(r"^\s*```.*?^\s*```", re.MULTILINE | re.DOTALL)


def sentences(text: str) -> int:
    return len(SENTENCE_BREAK.findall(ABBREVIATION.sub("eg", text.strip()))) + 1


# A skimming reader takes a body's or a comment's point from its first paragraph, which a question
# plus the clause that makes it answerable can need two sentences for.
MAX_POINT_SENTENCES = 2


def buries_its_point(text: str) -> bool:
    first_paragraph = BLANK_LINE.split(CODE_BLOCK.sub("", text), maxsplit=1)[0]
    return sentences(first_paragraph) > MAX_POINT_SENTENCES


def buried_points(review: Review) -> tuple[str, ...]:
    """The body and each comment whose first paragraph runs past its point. Advice only."""
    found = ["body"] if buries_its_point(review.body) else []
    found += [
        f"comments[{i}] {c.path}:{c.line}"
        for i, c in enumerate(review.comments)
        if buries_its_point(c.body)
    ]
    return tuple(found)


BodySectionHeading = Literal[
    "What the comments address:", "What the findings address:", "Why it's safe to merge:"
]
SECTION_HEADINGS: tuple[BodySectionHeading, ...] = get_args(BodySectionHeading)
SUMMARY_HEADINGS: tuple[BodySectionHeading, ...] = (
    "What the comments address:",
    "What the findings address:",
)
CHECKS_HEADING: BodySectionHeading = "Why it's safe to merge:"
BOLD_LINE = re.compile(r"^\*\*([^*\n]+:)\*\*\s*(.*)$")
# The stance, the approach paragraph and prior reviews.
MAX_PROSE_PARAGRAPHS = 3


@dataclass(frozen=True)
class FindingLocation:
    path: str
    line: int


@dataclass(frozen=True)
class FindingGroup:
    """One bullet of the summary list: findings that share what a person would notice.

    `locations` is None when the bullet does not end in a parenthesised group, and empty when that
    group names no location, as the instruction for a finding with no line to cite does.
    """

    locations: tuple[FindingLocation, ...] | None


@dataclass(frozen=True)
class BodyShape:
    section_headings: tuple[BodySectionHeading, ...]
    unknown_headings: tuple[str, ...]
    prose_paragraphs: int
    checks_listed: bool
    finding_groups: tuple[FindingGroup, ...]


TRAILING_GROUP = re.compile(r"\(([^()]*)\)\s*$")
LOCATION = re.compile(r"`?([^\s`,()]+):(\d+(?:,\d+)*)`?")


def read_finding_group(text: str) -> FindingGroup:
    group = TRAILING_GROUP.search(text)
    if group is None:
        return FindingGroup(None)
    locations = tuple(
        FindingLocation(path, int(n))
        for path, ns in LOCATION.findall(group.group(1))
        for n in ns.split(",")
    )
    return FindingGroup(locations)


def as_section_heading(label: str) -> BodySectionHeading | None:
    normalized = label.replace("’", "'")
    for heading in SECTION_HEADINGS:
        if normalized == heading:
            return heading
    return None


def read_body_shape(body: str) -> BodyShape:
    """Read the body's parts from its text: headings, prose paragraphs and summary bullets."""
    headings: list[BodySectionHeading] = []
    unknown: list[str] = []
    prose = 0
    checks_listed = False
    groups: list[str] = []
    section: BodySectionHeading | None = None
    in_prose = False
    # The one prose paragraph the checks section may hold is the fix-commit sentence.
    fix_commit_sentence_taken = False
    # A wrapped line belongs to the last list item, which may be an evidence sub-bullet.
    last_item_was_group = False
    for line in CODE_BLOCK.sub("", body).splitlines():
        if not line.strip():
            in_prose = False
            continue
        bold = BOLD_LINE.match(line)
        heading = as_section_heading(bold.group(1)) if bold else None
        # Only the checks heading may share its line, with the fix-commit sentence.
        if bold and heading is not None and (heading == CHECKS_HEADING or not bold.group(2)):
            headings.append(heading)
            section, in_prose = heading, False
            fix_commit_sentence_taken = bool(bold.group(2))
        elif bold and not bold.group(2):
            unknown.append(f"**{bold.group(1)}**")
            in_prose = False
        elif LIST_ITEM.match(line):
            in_prose = False
            last_item_was_group = section in SUMMARY_HEADINGS and not line[0].isspace()
            if section == CHECKS_HEADING:
                checks_listed = True
            elif last_item_was_group:
                groups.append(line.strip())
        elif line[0].isspace() and groups and section in SUMMARY_HEADINGS:
            if last_item_was_group:
                groups[-1] += " " + line.strip()
        elif not in_prose:
            in_prose = True
            if section == CHECKS_HEADING and not checks_listed and not fix_commit_sentence_taken:
                fix_commit_sentence_taken = True
            else:
                prose += 1
    return BodyShape(
        section_headings=tuple(headings),
        unknown_headings=tuple(unknown),
        prose_paragraphs=prose,
        checks_listed=checks_listed,
        finding_groups=tuple(read_finding_group(g) for g in groups),
    )


def summary_gaps(review: Review, shape: BodyShape) -> tuple[str, ...]:
    """Summary bullets that do not end in their locations, and inline comments the list leaves out
    or names twice. Advice only."""
    gaps = [
        f"bullet {i} does not end in its locations in parentheses"
        for i, group in enumerate(shape.finding_groups, start=1)
        if group.locations is None
    ]
    if not review.comments:
        return tuple(gaps)
    if not any(h in SUMMARY_HEADINGS for h in shape.section_headings):
        return (f"body has inline comments but no **{SUMMARY_HEADINGS[0]}** list", *gaps)
    for i, c in enumerate(review.comments):
        where = FindingLocation(c.path, c.line)
        n = sum(where in (g.locations or ()) for g in shape.finding_groups)
        if n == 0:
            gaps.append(f"comments[{i}] {c.path}:{c.line} is in no bullet of the list")
        elif n > 1:
            gaps.append(f"comments[{i}] {c.path}:{c.line} is in {n} bullets of the list")
    return tuple(gaps)


# Words that turn an approval back into a request. An inline comment may still say what the
# reviewer would pick, so only obligation is noted there; the body also notes preference and
# timing, which an approval leaves to the author.
_OBLIGATION = (
    r"\bmust\b|\bneeds? (?:fixing|to be fixed)\b|\brequired\b|(?<!non-)\bblock(?:ers?|ing)\b"
)
_PREFERENCE = r"\bI[’']d\b|\bstrongly consider\b|\brecommend(?:ed)?\b"
_TIMING = r"\bbefore (?:you |this )?merg(?:e|es|ing)\b"
COMMENT_ASKS = re.compile(_OBLIGATION, re.IGNORECASE)
BODY_ASKS = re.compile(f"{_OBLIGATION}|{_PREFERENCE}|{_TIMING}", re.IGNORECASE)


def prose(body: str) -> str:
    """The body's prose paragraphs, without its headings, lists and code blocks."""
    return "\n".join(
        line
        for line in CODE_BLOCK.sub("", body).splitlines()
        if not LIST_ITEM.match(line) and not BOLD_LINE.match(line) and not line[:1].isspace()
    )


def approval_asks(review: Review) -> tuple[tuple[str, str], ...]:
    """Where an approval asks the author for something, with the words that do it. Advice only.

    Only the body's prose can ask: a summary bullet describes what goes wrong.
    """
    if review.event != "APPROVE":
        return ()
    found = [("body", m.group(0)) for m in [BODY_ASKS.search(prose(review.body))] if m]
    found += [
        (f"comments[{i}] {c.path}:{c.line}", m.group(0))
        for i, c in enumerate(review.comments)
        if (m := COMMENT_ASKS.search(c.body))
    ]
    return tuple(found)


@dataclass(frozen=True)
class Open:
    pass


@dataclass(frozen=True)
class Merged:
    at: datetime
    by: str


@dataclass(frozen=True)
class Closed:
    at: datetime


PullRequestState = Open | Merged | Closed


@dataclass(frozen=True)
class PullRequest:
    opened_by_bot: bool
    files: tuple[str, ...]
    state: PullRequestState


def parse_github_time(raw: Any, field: str, pr: int) -> datetime:
    if not isinstance(raw, str):
        raise SystemExit(f"GitHub gave PR {pr} no {field}; nothing was posted.")
    try:
        return datetime.fromisoformat(raw).astimezone(UTC)
    except ValueError:
        raise SystemExit(
            f"GitHub gave PR {pr} an unreadable {field}: {raw!r}; nothing was posted."
        ) from None


def parse_state(raw: dict[str, Any], pr: int) -> PullRequestState:
    match raw.get("state"):
        case "OPEN":
            return Open()
        case "MERGED":
            by = raw.get("mergedBy")
            if not isinstance(by, str):
                raise SystemExit(f"GitHub gave merged PR {pr} no mergedBy; nothing was posted.")
            return Merged(at=parse_github_time(raw.get("mergedAt"), "mergedAt", pr), by=by)
        case "CLOSED":
            return Closed(at=parse_github_time(raw.get("closedAt"), "closedAt", pr))
        case other:
            raise SystemExit(
                f"PR {pr} is in a state this script does not know: {other!r}; nothing was posted."
            )


def read_pull_request(repo: str, pr: int) -> PullRequest:
    result = subprocess.run(
        [
            "gh",
            "pr",
            "view",
            str(pr),
            "-R",
            repo,
            "--json",
            "author,files,state,mergedAt,closedAt,mergedBy",
            "--jq",
            "{bot: .author.is_bot, files: [.files[].path], state, mergedAt, closedAt,"
            " mergedBy: .mergedBy.login}",
        ],
        stdin=subprocess.DEVNULL,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"Could not read PR {pr} in {repo}; nothing was posted.\n{result.stderr}")
    raw = json.loads(result.stdout)
    return PullRequest(
        opened_by_bot=raw["bot"] is True, files=tuple(raw["files"]), state=parse_state(raw, pr)
    )


def utc_minute(at: datetime) -> str:
    return at.strftime("%Y-%m-%d %H:%M UTC")


def not_open_refusal(state: PullRequestState) -> str | None:
    """Why nothing should be posted to this PR, or None while it is open."""
    match state:
        case Open():
            return None
        case Merged(at=at, by=by):
            return (
                f"This PR was merged by {by} at {utc_minute(at)}, so nobody can act on a review "
                "of it. A fix belongs on a new branch from the PR's base. Nothing was posted."
            )
        case Closed(at=at):
            return (
                f"This PR was closed without merging at {utc_minute(at)}, so nobody can act on a "
                "review of it, and its changes never reached the base. Nothing was posted."
            )
        case _:
            assert_never(state)


PUSH_PERMISSIONS = frozenset({"ADMIN", "MAINTAIN", "WRITE"})


def can_push(repo: str) -> bool:
    result = subprocess.run(
        ["gh", "repo", "view", repo, "--json", "viewerPermission", "--jq", ".viewerPermission"],
        stdin=subprocess.DEVNULL,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Could not read your access to {repo}; nothing was posted.\n{result.stderr}"
        )
    return result.stdout.strip() in PUSH_PERMISSIONS


def bot_refusal_reason(review: Review, pull_request: PullRequest) -> str | None:
    """What a bot's PR cannot take from this review, or None when it can take all of it."""
    if not pull_request.opened_by_bot:
        return None
    if review.event == "REQUEST_CHANGES":
        return "a change request"
    if review.comments:
        return "inline comments"
    return None


def bot_refusal(reason: str, pushable: bool) -> str:
    advice = (
        "fix the findings on the PR's branch instead, or name any you leave unfixed in the "
        "review's body."
        if pushable
        else "you cannot push to this repo, so post a Comment with the findings in its body."
    )
    return f"A bot opened this PR, so nobody can act on {reason}: {advice} Nothing was posted."


# Manifests and lockfiles whose change means the PR adopts releases no diff shows.
DEPENDENCY_FILES = frozenset(
    {
        "Cargo.toml",
        "Cargo.lock",
        "package.json",
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "bun.lockb",
        "pyproject.toml",
        "uv.lock",
        "poetry.lock",
        "Pipfile",
        "Pipfile.lock",
        "go.mod",
        "go.sum",
        "Gemfile",
        "Gemfile.lock",
        "composer.json",
        "composer.lock",
    }
)
REQUIREMENTS_FILE = re.compile(r"requirements.*\.txt")


def changes_dependencies(pull_request: PullRequest) -> bool:
    names = (Path(f).name for f in pull_request.files)
    return any(n in DEPENDENCY_FILES or REQUIREMENTS_FILE.fullmatch(n) for n in names)


def lacks_check_list(review: Review, pull_request: PullRequest, shape: BodyShape) -> bool:
    """An approval of a dependency update with nothing listed under its checks heading."""
    return (
        review.event == "APPROVE" and changes_dependencies(pull_request) and not shape.checks_listed
    )


def post(repo: str, pr: int, payload: dict[str, Any]) -> str:
    result = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{repo}/pulls/{pr}/reviews",
            "--method",
            "POST",
            "--input",
            "-",
        ],
        input=json.dumps(payload),
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(posting_failure(repo, pr, result.stderr))
    return json.loads(result.stdout).get("html_url", "")


# gh ends an HTTP error with the status, such as "gh: Unprocessable Entity (HTTP 422)"
REFUSED = re.compile(r"\(HTTP 4\d\d\)")


def posting_failure(repo: str, pr: int, stderr: str) -> str:
    """Say whether the review exists. A 4xx answer is GitHub refusing it. Any other failure, such as
    a 5xx or a dropped connection, can come after GitHub saved the review, so it may exist."""
    if REFUSED.search(stderr):
        return f"GitHub refused the review, so nothing was posted.\n{stderr}"
    return (
        "The review may have been posted: GitHub's answer was not a refusal, or never arrived. "
        f"Before posting again, read the PR's reviews with "
        f"`gh pr view {pr} -R {repo} --json reviews`.\n{stderr}"
    )


def main() -> None:
    # allow_abbrev=False: a post always spells out --post, which is what a permission rule matches.
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("pr", type=int, help="PR number")
    parser.add_argument("review_file", type=Path, help="path to the review JSON file")
    parser.add_argument(
        "--repo",
        required=True,
        help="target repository as OWNER/NAME; required so the review cannot land on a PR "
        "with the same number in whatever repo the shell happens to be in",
    )
    parser.add_argument(
        "--post",
        action="store_true",
        help="post the review; without it, print the payload that would be sent and post nothing",
    )
    args = parser.parse_args()

    review = parse_review(read_review_file(args.review_file))
    payload = to_api_payload(review)
    pull_request = read_pull_request(args.repo, args.pr)
    closed = not_open_refusal(pull_request.state)
    if closed is not None:
        raise SystemExit(closed)
    reason = bot_refusal_reason(review, pull_request)
    if reason is not None:
        raise SystemExit(bot_refusal(reason, can_push(args.repo)))

    if not args.post:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        shape = read_body_shape(review.body)
        for where in buried_points(review):
            print(
                f"note: {where} takes more than {MAX_POINT_SENTENCES} sentences before its first "
                "blank line. Put its point alone in the first paragraph, then the reasoning.",
                file=sys.stderr,
            )
        for heading in shape.unknown_headings:
            print(
                f"note: {heading} is not one of the body's section headings "
                f"({', '.join(f'**{h}**' for h in SECTION_HEADINGS)}).",
                file=sys.stderr,
            )
        if shape.prose_paragraphs > MAX_PROSE_PARAGRAPHS:
            print(
                f"note: body has {shape.prose_paragraphs} paragraphs of prose, but only the "
                "stance, the approach and prior reviews are prose. Move the rest into the list "
                "or the comments.",
                file=sys.stderr,
            )
        for gap in summary_gaps(review, shape):
            print(f"note: {gap}.", file=sys.stderr)
        for where, words in approval_asks(review):
            print(
                f'note: {where} says "{words}", but an approval leaves every finding to the '
                "author. Reread it, and describe consequences rather than asking for a fix.",
                file=sys.stderr,
            )
        if lacks_check_list(review, pull_request, shape):
            print(
                "note: this approves a dependency update, but nothing is listed under a "
                f"**{CHECKS_HEADING}** heading. Add one, then a bullet per check with its result.",
                file=sys.stderr,
            )
        return

    url = post(args.repo, args.pr, payload)
    n = len(payload["comments"])
    inline = f" with {n} inline comment{'s' if n != 1 else ''}" if n else ""
    print(f"Review posted ({payload['event']}){inline}: {url}")


if __name__ == "__main__":
    main()
