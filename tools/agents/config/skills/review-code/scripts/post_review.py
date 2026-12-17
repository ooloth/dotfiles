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
sent, without posting. Only --post sends the review, so a permission rule that matches --post
holds the post and lets the dry run through; the flag cannot be abbreviated. The dry run also
notes on stderr any body that runs several sentences together in one paragraph, so its point
can be split off before posting (a comment within its length limit is exempt), a body or comment
over its word limit (list items and code blocks are not counted), an approval of a dependency update
whose body lists no checks under its "Why it's safe to merge:" label, and an approval that asks for a fix ("must", "required", and in the body
also "I'd" or "before you merge"). The notes never block.

Both modes read the PR once with `gh pr view` first, and refuse a PR that has merged or closed,
since nobody can act on a review of it. The refusal says when it merged and who merged it, or when
it closed. A PR state the script does not know is refused too. On a PR a bot opened, such as
Dependabot's, both modes refuse a change request and inline comments, because a bot can neither
read a review nor push a fix. The refusal reads your access with `gh repo view`: findings are fixed on the PR's
branch when you can push to it, and go in a Comment's body when you cannot.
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
# GitHub's web editor saves a blank line as CRLF, often after a trailing space.
BLANK_LINE = re.compile(r"\n[ \t\r]*\n")


def is_unbroken(body: str) -> bool:
    """True when several sentences share one paragraph, so the point does not stand out."""
    return BLANK_LINE.search(body) is None and SENTENCE_BREAK.search(body) is not None


# Limits the user set so an author reads a review in one pass rather than skimming it.
MAX_BODY_WORDS = 100
MAX_COMMENT_WORDS = 60
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\S", re.MULTILINE)
CODE_BLOCK = re.compile(r"^\s*```.*?^\s*```", re.MULTILINE | re.DOTALL)


def word_count(body: str) -> int:
    """Words of prose. A list, such as a dependency check list, and a code example are scanned."""
    prose = CODE_BLOCK.sub("", body)
    return sum(len(line.split()) for line in prose.splitlines() if not LIST_ITEM.match(line))


def unbroken_bodies(review: Review) -> tuple[str, ...]:
    """Where a reader skimming the review cannot pick out the point. Advice, never a refusal.

    A comment within the length limit may keep its sentences in one paragraph: splitting it only
    adds lines for the author to read.
    """
    found = ["body"] if is_unbroken(review.body) else []
    found += [
        f"comments[{i}] {c.path}:{c.line}"
        for i, c in enumerate(review.comments)
        if is_unbroken(c.body) and word_count(c.body) > MAX_COMMENT_WORDS
    ]
    return tuple(found)


def long_bodies(review: Review, pull_request: PullRequest) -> tuple[tuple[str, int, int], ...]:
    """Each body over its length limit, with its word count and the limit. Advice only.

    A bot's PR takes no inline comments, so its body carries every finding's evidence and has no
    limit.
    """
    found = []
    if not pull_request.opened_by_bot and (n := word_count(review.body)) > MAX_BODY_WORDS:
        found.append(("body", n, MAX_BODY_WORDS))
    for i, c in enumerate(review.comments):
        if (n := word_count(c.body)) > MAX_COMMENT_WORDS:
            found.append((f"comments[{i}] {c.path}:{c.line}", n, MAX_COMMENT_WORDS))
    return tuple(found)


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


def approval_asks(review: Review) -> tuple[tuple[str, str], ...]:
    """Where an approval asks the author for something, with the words that do it. Advice only."""
    if review.event != "APPROVE":
        return ()
    found = [("body", m.group(0)) for m in [BODY_ASKS.search(review.body)] if m]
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


# The body's other lists, a summary of the findings and a bot's evidence, are not checks, so only a
# list under this label counts, up to the next bold label.
CHECKS_LABEL = re.compile(r"^\*\*Why it['’]s safe to merge:\*\*\s*$", re.MULTILINE)
BOLD_LABEL = re.compile(r"^\*\*[^*\n]+:\*\*\s*$", re.MULTILINE)


def lists_checks(body: str) -> bool:
    label = CHECKS_LABEL.search(body)
    if label is None:
        return False
    section = BOLD_LABEL.split(body[label.end() :], maxsplit=1)[0]
    return LIST_ITEM.search(section) is not None


def lacks_check_list(review: Review, pull_request: PullRequest) -> bool:
    """An approval of a dependency update whose body shows no list of the checks behind it."""
    return (
        review.event == "APPROVE"
        and changes_dependencies(pull_request)
        and not lists_checks(review.body)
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
        for where in unbroken_bodies(review):
            print(
                f"note: {where} runs several sentences together in one paragraph. "
                "Reread it, and split off its point unless it reads better whole.",
                file=sys.stderr,
            )
        for where, n, limit in long_bodies(review, pull_request):
            print(
                f"note: {where} runs to {n} words, over the {limit}-word limit. "
                "Cut what the author can see in the diff, unless every word is needed.",
                file=sys.stderr,
            )
        for where, words in approval_asks(review):
            print(
                f'note: {where} says "{words}", but an approval leaves every finding to the '
                "author. Reread it, and describe consequences rather than asking for a fix.",
                file=sys.stderr,
            )
        if lacks_check_list(review, pull_request):
            print(
                "note: this approves a dependency update, but the body lists no checks. "
                "Add a **Why it's safe to merge:** line, then one bullet per check with its result.",
                file=sys.stderr,
            )
        return

    url = post(args.repo, args.pr, payload)
    n = len(payload["comments"])
    inline = f" with {n} inline comment{'s' if n != 1 else ''}" if n else ""
    print(f"Review posted ({payload['event']}){inline}: {url}")


if __name__ == "__main__":
    main()
