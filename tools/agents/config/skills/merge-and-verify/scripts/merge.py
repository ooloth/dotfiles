#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.15"
# dependencies = ["pydantic>=2"]
# ///
"""Merge a pull request only when every mechanical condition for merging it holds.

merge-and-verify judges what takes judgement (what trunk changed, whether review threads were
answered, the repo's merge-time steps) and then calls this script with the head commit it checked.
The script reads the PR from GitHub and refuses unless all of these hold:

- the head is still the commit the caller checked
- the PR is open and not a draft
- the PR changes at least one file: a head whose tree matches its base would merge as an empty
  commit while every other condition still holds
- someone's latest review approves it, on any commit, and no reviewer's latest review requests
  changes: a push to an approved PR never undoes its approval. A dismissed review counts as no
  review from that reviewer, so it removes their approval or change request and refuses nothing by
  itself. The repo owner's own PR, merged by the owner, needs no approval, because GitHub never lets
  an author approve their own PR and on a personal repo nobody else can
- every check on the head passed. A head with no checks at all passes only when the caller passes
  `--no-ci-expected` with a reason naming the CI config it read and why that config skips this
  PR, or when none of the repo's last 5 merged PRs ran a check, so the repo runs no CI. A reason
  given is printed with the result. Given for a head whose checks ran or are running, it is a
  refusal, because the reading it rests on was wrong
- GitHub says it can merge
- the repo allows at least one merge method

A check still running is a wait, not a refusal: when the running checks are all that stands
between the PR and merging, the script exits 3 so the caller checks again later.

Then it merges with the repo's allowed method (squash first) and `--match-head-commit`, so a push in
the moment between checking and merging fails at GitHub instead of merging an unchecked head. It is
the only path agents merge through, so `settings.json` can permit this one command without
permitting `gh pr merge`.

Usage:
  merge.py <pr-number> --repo OWNER/NAME --head <40-hex SHA> [--no-ci-expected REASON]
           [--check-only]

Exit codes:
  0  merged (or, with --check-only, ready to merge)
  1  not merged: a condition failed or GitHub refused the merge; every reason is printed
  2  could not run: bad arguments or a GitHub read failed
  3  not merged yet: only checks still running stand in the way; check again later

Requires `gh`, authenticated.
"""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Any, Literal, NewType, assert_never

from pydantic import BaseModel, ConfigDict, ValidationError

RepoSlug = NewType("RepoSlug", str)
GitHubLogin = NewType("GitHubLogin", str)
CommitSha = NewType("CommitSha", str)
MergeMethod = Literal["squash", "merge", "rebase"]

PR_FIELDS = (
    "state,isDraft,author,headRefOid,mergeStateStatus,changedFiles,reviews,statusCheckRollup"
)
REPO_FIELDS = "squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed"
MERGED_PR_FIELDS = "statusCheckRollup"
# How many recent merged PRs show whether a repo runs CI anywhere. One that ran a check is enough to
# say it does, and then a head with no checks needs the caller's reason. Five, so a repo that drops
# its CI needs a reason on only its next five merges.
CI_HISTORY_SAMPLE = 5
PASSING_CONCLUSIONS = {"SUCCESS", "NEUTRAL", "SKIPPED"}
RUNNING_CONTEXT_STATES = {"PENDING", "EXPECTED"}
MERGEABLE_STATES = {"CLEAN", "HAS_HOOKS"}
# What GitHub reports while a check is still running, so it is part of the same wait.
WAITING_MERGE_STATES = {"BLOCKED", "UNSTABLE", "UNKNOWN"}


# GitHub's answers, parsed at the boundary


class _Answer(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class _Author(_Answer):
    login: str


class _Commit(_Answer):
    oid: str


class _Review(_Answer):
    author: _Author | None = None
    state: str
    commit: _Commit | None = None
    submittedAt: str | None = None


class _Check(_Answer):
    # A CheckRun has name/status/conclusion; a StatusContext has context/state.
    name: str | None = None
    context: str | None = None
    status: str | None = None
    conclusion: str | None = None
    state: str | None = None


class _PullRequest(_Answer):
    state: str
    isDraft: bool
    author: _Author
    headRefOid: str
    mergeStateStatus: str
    changedFiles: int
    reviews: list[_Review]
    statusCheckRollup: list[_Check] | None = None


class _MergedPullRequest(_Answer):
    statusCheckRollup: list[_Check] | None = None


class _Repo(_Answer):
    squashMergeAllowed: bool
    mergeCommitAllowed: bool
    rebaseMergeAllowed: bool


# Domain types


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    running: bool
    shown_state: str

    def __post_init__(self) -> None:
        assert not (self.passed and self.running), f"check {self.name} both passed and running"


@dataclass(frozen=True)
class PullRequestState:
    open: bool
    shown_state: str
    draft: bool
    author: GitHubLogin
    repo: RepoSlug
    head: CommitSha
    approved_by: tuple[str, ...]
    changes_requested_by: tuple[str, ...]
    checks: tuple[Check, ...]
    merge_state: str
    changed_files: int
    allowed_methods: tuple[MergeMethod, ...]

    def __post_init__(self) -> None:
        assert self.changed_files >= 0, f"GitHub reported {self.changed_files} changed files"

    def is_owners_own_pr_merged_by(self, viewer: GitHubLogin) -> bool:
        owner = self.repo.split("/")[0].lower()
        return self.author.lower() == owner and viewer.lower() == owner


@dataclass(frozen=True)
class MergedPr:
    ran_checks: bool


@dataclass(frozen=True)
class CiHistory:
    """The repo's most recent merged PRs, newest first."""

    prs: tuple[MergedPr, ...]

    def __post_init__(self) -> None:
        assert len(self.prs) <= CI_HISTORY_SAMPLE, f"read {len(self.prs)} merged PRs"

    @property
    def sampled(self) -> int:
        return len(self.prs)

    @property
    def with_checks(self) -> int:
        return sum(1 for pr in self.prs if pr.ran_checks)

    @property
    def runs_no_ci(self) -> bool:
        return self.sampled > 0 and self.with_checks == 0


@dataclass(frozen=True)
class NoCiExpected:
    """The caller's reason the repo's CI doesn't run for this PR, naming the config it read."""

    reason: str

    def __post_init__(self) -> None:
        assert self.reason.strip() == self.reason, f"reason not stripped: {self.reason!r}"
        assert self.reason, "an empty reason"
        assert "\n" not in self.reason, f"a reason over several lines: {self.reason!r}"


@dataclass(frozen=True)
class RepoWithoutCi:
    """None of the repo's last `sampled` merged PRs ran a check."""

    sampled: int


WithoutCi = RepoWithoutCi | NoCiExpected


@dataclass(frozen=True)
class HeadMoved:
    checked: CommitSha
    now: CommitSha


@dataclass(frozen=True)
class Closed:
    state: str


@dataclass(frozen=True)
class Draft:
    pass


@dataclass(frozen=True)
class NoChanges:
    pass


@dataclass(frozen=True)
class NoApproval:
    pass


@dataclass(frozen=True)
class ChangesRequested:
    by: str


@dataclass(frozen=True)
class CheckFailed:
    name: str
    state: str


@dataclass(frozen=True)
class CheckRunning:
    name: str
    state: str


@dataclass(frozen=True)
class NoChecks:
    sampled: int
    with_checks: int


@dataclass(frozen=True)
class ChecksRanDespiteNoCiExpected:
    """The caller said CI wouldn't run, but checks ran or are running on the head."""

    count: int


@dataclass(frozen=True)
class NotMergeable:
    merge_state: str


@dataclass(frozen=True)
class NoAllowedMethod:
    pass


Refusal = (
    HeadMoved
    | Closed
    | Draft
    | NoChanges
    | NoApproval
    | ChangesRequested
    | CheckFailed
    | CheckRunning
    | NoChecks
    | ChecksRanDespiteNoCiExpected
    | NotMergeable
    | NoAllowedMethod
)


@dataclass(frozen=True)
class Ready:
    method: MergeMethod
    # Set when the head ran no checks, so the caller can say why that was allowed.
    without_ci: WithoutCi | None = None


@dataclass(frozen=True)
class Waiting:
    """Only checks still running, and GitHub's state while they run, stand in the way."""

    waits: tuple[CheckRunning | NotMergeable, ...]


@dataclass(frozen=True)
class NotReady:
    refusals: tuple[Refusal, ...]


Verdict = Ready | Waiting | NotReady


@dataclass(frozen=True)
class Merged:
    merge_commit: str


@dataclass(frozen=True)
class MergeRefused:
    message: str


@dataclass(frozen=True)
class ReadFailed:
    call: str
    message: str


# Parsing


def parse_pull_request(
    raw: dict[str, Any], repo: dict[str, Any], slug: RepoSlug
) -> PullRequestState:
    pr = _PullRequest.model_validate(raw)
    allowed = _Repo.model_validate(repo)
    latest: dict[str, _Review] = {}
    for review in pr.reviews:
        login = review.author.login if review.author else "(unknown)"
        if review.state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            latest[login] = review
    approved = tuple(sorted(login for login, r in latest.items() if r.state == "APPROVED"))
    changes = tuple(sorted(login for login, r in latest.items() if r.state == "CHANGES_REQUESTED"))
    methods: list[MergeMethod] = []
    if allowed.squashMergeAllowed:
        methods.append("squash")
    if allowed.mergeCommitAllowed:
        methods.append("merge")
    if allowed.rebaseMergeAllowed:
        methods.append("rebase")
    return PullRequestState(
        open=pr.state == "OPEN",
        shown_state=pr.state,
        draft=pr.isDraft,
        author=GitHubLogin(pr.author.login),
        repo=slug,
        head=CommitSha(pr.headRefOid),
        approved_by=approved,
        changes_requested_by=changes,
        checks=tuple(_check(c) for c in pr.statusCheckRollup or []),
        merge_state=pr.mergeStateStatus,
        changed_files=pr.changedFiles,
        allowed_methods=tuple(methods),
    )


def parse_ci_history(raw: list[dict[str, Any]]) -> CiHistory:
    prs = [_MergedPullRequest.model_validate(item) for item in raw]
    return CiHistory(tuple(MergedPr(bool(pr.statusCheckRollup)) for pr in prs))


def _check(raw: _Check) -> Check:
    name = raw.name or raw.context or "(unnamed check)"
    if raw.context is not None and raw.name is None:
        state = raw.state or "UNKNOWN"
        return Check(name, state == "SUCCESS", state in RUNNING_CONTEXT_STATES, state)
    if raw.status != "COMPLETED":
        return Check(name, False, True, raw.status or "UNKNOWN")
    conclusion = raw.conclusion or "UNKNOWN"
    return Check(name, conclusion in PASSING_CONCLUSIONS, False, conclusion)


# Judging


def judge(
    state: PullRequestState,
    checked_head: CommitSha,
    viewer: GitHubLogin,
    history: CiHistory | None = None,
    no_ci_expected: NoCiExpected | None = None,
) -> Verdict:
    """Judge the PR. `history` is read only for a head with no checks; None means it wasn't.

    `no_ci_expected` is the caller's reason CI doesn't run for this PR, if it gave one.
    """
    refusals: list[Refusal] = []
    if state.head != checked_head:
        refusals.append(HeadMoved(checked_head, state.head))
    if not state.open:
        refusals.append(Closed(state.shown_state))
    if state.draft:
        refusals.append(Draft())
    if state.changed_files == 0:
        refusals.append(NoChanges())
    if not state.approved_by and not state.is_owners_own_pr_merged_by(viewer):
        refusals.append(NoApproval())
    refusals.extend(ChangesRequested(by) for by in state.changes_requested_by)
    without_ci: WithoutCi | None = None
    if not state.checks:
        assert history is not None, "a head with no checks judged without the repo's CI history"
        match judge_no_checks(history, no_ci_expected):
            case NoChecks() as refusal:
                refusals.append(refusal)
            case RepoWithoutCi() | NoCiExpected() as allowed:
                without_ci = allowed
            case unexpected:
                assert_never(unexpected)
    elif no_ci_expected is not None:
        refusals.append(ChecksRanDespiteNoCiExpected(len(state.checks)))
    running = [CheckRunning(c.name, c.shown_state) for c in state.checks if c.running]
    refusals.extend(running)
    refusals.extend(
        CheckFailed(c.name, c.shown_state) for c in state.checks if not c.passed and not c.running
    )
    if state.merge_state not in MERGEABLE_STATES:
        refusals.append(NotMergeable(state.merge_state))
    if not state.allowed_methods:
        refusals.append(NoAllowedMethod())
    if not refusals:
        return Ready(state.allowed_methods[0], without_ci)
    waits = [
        r
        for r in refusals
        if isinstance(r, CheckRunning | NotMergeable) and _is_wait(r, any_running=bool(running))
    ]
    if len(waits) == len(refusals):
        verdict: Verdict = Waiting(tuple(waits))
        assert running, "a wait with no check still running"
        return verdict
    verdict = NotReady(tuple(refusals))
    assert verdict.refusals, "NotReady with no refusal"
    return verdict


def judge_no_checks(
    history: CiHistory, no_ci_expected: NoCiExpected | None
) -> RepoWithoutCi | NoCiExpected | NoChecks:
    """Say whether a head that ran no checks may merge without them.

    A reason the caller gave wins over the repo-wide rule, so it is printed whenever it is given.
    """
    if no_ci_expected is not None:
        return no_ci_expected
    if history.runs_no_ci:
        return RepoWithoutCi(history.sampled)
    return NoChecks(history.sampled, history.with_checks)


def _is_wait(refusal: CheckRunning | NotMergeable, any_running: bool) -> bool:
    match refusal:
        case CheckRunning():
            return True
        case NotMergeable(merge_state):
            return any_running and merge_state in WAITING_MERGE_STATES
        case _:
            assert_never(refusal)


def describe(refusal: Refusal) -> str:
    match refusal:
        case HeadMoved(checked, now):
            return f"the head moved: checked {checked}, now {now}"
        case Closed(state):
            return f"the PR is {state.lower()}, not open"
        case Draft():
            return "the PR is a draft"
        case NoChanges():
            return "the PR changes no files: its head's tree matches its base"
        case NoApproval():
            return "nobody has approved the PR"
        case ChangesRequested(by):
            return f"{by}'s latest review requests changes"
        case CheckFailed(name, state):
            return f"check {name!r} has not passed ({state})"
        case CheckRunning(name, state):
            return f"check {name!r} is still running ({state})"
        case NoChecks(sampled=0):
            return (
                "no checks ran on the head, and the repo has no merged PR to show it runs no CI."
                + _NO_CI_EXPECTED_HINT
            )
        case NoChecks(sampled, with_checks):
            return (
                f"no checks ran on the head, though {with_checks} of the repo's last {sampled}"
                " merged PRs ran checks." + _NO_CI_EXPECTED_HINT
            )
        case ChecksRanDespiteNoCiExpected(count):
            return (
                f"--no-ci-expected was given, but {count} check(s) ran or are running on the"
                " head, so the CI config was misread; run again without it"
            )
        case NotMergeable(merge_state):
            return f"GitHub says it can't merge yet ({merge_state})"
        case NoAllowedMethod():
            return "the repo allows no merge method"
        case _:
            assert_never(refusal)


_NO_CI_EXPECTED_HINT = (
    " If CI wasn't meant to run, read what starts the repo's CI and run again with"
    " --no-ci-expected and a reason naming that config and why it skips this PR"
)


# GitHub calls


def gh(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=False)


@dataclass(frozen=True)
class Reading:
    state: PullRequestState
    viewer: GitHubLogin


def read_ci_history(repo: RepoSlug) -> CiHistory | ReadFailed:
    call = gh(
        "pr", "list", "-R", repo, "--state", "merged", "--limit", str(CI_HISTORY_SAMPLE),
        "--json", MERGED_PR_FIELDS,
    )  # fmt: skip
    if call.returncode != 0:
        return ReadFailed("gh pr list", call.stderr.strip())
    try:
        return parse_ci_history(json.loads(call.stdout))
    except (json.JSONDecodeError, ValidationError) as error:
        return ReadFailed("parsing GitHub's merged PRs", str(error).splitlines()[0])


def read(pr: str, repo: RepoSlug) -> Reading | ReadFailed:
    pr_call = gh("pr", "view", pr, "-R", repo, "--json", PR_FIELDS)
    if pr_call.returncode != 0:
        return ReadFailed("gh pr view", pr_call.stderr.strip())
    repo_call = gh("repo", "view", repo, "--json", REPO_FIELDS)
    if repo_call.returncode != 0:
        return ReadFailed("gh repo view", repo_call.stderr.strip())
    user_call = gh("api", "user", "--jq", ".login")
    viewer = user_call.stdout.strip()
    if user_call.returncode != 0 or not viewer:
        return ReadFailed("gh api user", user_call.stderr.strip() or "no login returned")
    try:
        state = parse_pull_request(json.loads(pr_call.stdout), json.loads(repo_call.stdout), repo)
    except (json.JSONDecodeError, ValidationError) as error:
        return ReadFailed("parsing GitHub's answer", str(error).splitlines()[0])
    return Reading(state, GitHubLogin(viewer))


def merge(pr: str, repo: RepoSlug, method: MergeMethod, head: CommitSha) -> Merged | MergeRefused:
    args = ("pr", "merge", pr, "-R", repo, f"--{method}", "--match-head-commit", head)
    assert args[-1] == head and args[-2] == "--match-head-commit", "merge without the head pinned"
    call = gh(*args)
    if call.returncode != 0:
        return MergeRefused(call.stderr.strip() or call.stdout.strip())
    after = gh("pr", "view", pr, "-R", repo, "--json", "mergeCommit")
    try:
        commit = json.loads(after.stdout)["mergeCommit"]["oid"]
    except json.JSONDecodeError, KeyError, TypeError:
        commit = "(merged; GitHub did not return the merge commit)"
    return Merged(commit)


@dataclass(frozen=True)
class BadReason:
    message: str


def parse_no_ci_expected(raw: str | None) -> NoCiExpected | None | BadReason:
    """Parse --no-ci-expected, or say what is wrong with it."""
    if raw is None:
        return None
    reason = raw.strip()
    if not reason:
        return BadReason(
            "--no-ci-expected needs a reason naming the CI config read and why it skips this PR."
        )
    if "\n" in reason:
        return BadReason("--no-ci-expected takes a one-line reason.")
    return NoCiExpected(reason)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pr")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument(
        "--no-ci-expected",
        metavar="REASON",
        help="why the repo's CI doesn't run for this PR, naming the CI config read; one line",
    )
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"\d+", args.pr):
        print(f"merge.py: {args.pr!r} is not a PR number.", file=sys.stderr)
        return 2
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo):
        print(f"merge.py: --repo is {args.repo!r}. Give it as OWNER/NAME.", file=sys.stderr)
        return 2
    if not re.fullmatch(r"[0-9a-f]{40}", args.head):
        print(
            f"merge.py: --head is {args.head!r}. Give the full 40-character commit you checked.",
            file=sys.stderr,
        )
        return 2
    no_ci_expected = parse_no_ci_expected(args.no_ci_expected)
    if isinstance(no_ci_expected, BadReason):
        print(f"merge.py: {no_ci_expected.message}", file=sys.stderr)
        return 2
    repo, head = RepoSlug(args.repo), CommitSha(args.head)

    reading = read(args.pr, repo)
    if isinstance(reading, ReadFailed):
        print(f"merge.py: {reading.call} failed: {reading.message}", file=sys.stderr)
        return 2
    state, viewer = reading.state, reading.viewer
    history: CiHistory | None = None
    if not state.checks:
        read_history = read_ci_history(repo)
        if isinstance(read_history, ReadFailed):
            print(f"merge.py: {read_history.call} failed: {read_history.message}", file=sys.stderr)
            return 2
        history = read_history
    verdict = judge(state, head, viewer, history, no_ci_expected)
    if not state.approved_by and state.is_owners_own_pr_merged_by(viewer):
        print(f"No approval needed: {viewer} owns {repo} and opened #{args.pr}")
    match verdict:
        case NotReady(refusals):
            print(f"Not merged. {len(refusals)} condition(s) failed:")
            for refusal in refusals:
                print(f"- {describe(refusal)}")
            return 1
        case Waiting(waits):
            print("Not merged yet. Waiting on:")
            for wait in waits:
                print(f"- {describe(wait)}")
            return 3
        case Ready(method, without_ci) if args.check_only:
            print(
                f"Ready to merge #{args.pr} at {head} with {method}, changing"
                f" {state.changed_files} files. Nothing was merged."
            )
            _say_without_ci(without_ci)
            return 0
        case Ready(method, without_ci):
            _say_without_ci(without_ci)
        case _:
            assert_never(verdict)
    outcome = merge(args.pr, repo, method, head)
    match outcome:
        case Merged(commit):
            print(
                f"Merged #{args.pr} at {head} with {method}, changing {state.changed_files} files."
                f" Merge commit: {commit}"
            )
            return 0
        case MergeRefused(message):
            print(f"Not merged. GitHub refused the merge: {message}")
            return 1
        case _:
            assert_never(outcome)


def _say_without_ci(without_ci: WithoutCi | None) -> None:
    match without_ci:
        case None:
            pass
        case RepoWithoutCi(sampled):
            print(
                f"No checks ran on the head, and none of the repo's last {sampled} merged PRs"
                " ran a check, so the repo runs no CI."
            )
        case NoCiExpected(reason):
            print(f"No checks ran on the head. The caller expects none: {reason}")
        case _:
            assert_never(without_ci)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
