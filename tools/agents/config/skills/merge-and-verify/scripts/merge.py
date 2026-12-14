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
- every check on the head passed. A head with no checks at all passes only where CI was not going
  to run on it: either none of the repo's last 5 merged PRs ran a check, so the repo runs no CI, or
  every top-level folder the PR changes went unchecked in its 3 most recent PRs, among the repo's
  last 50 merged PRs, that changed only that folder, so CI that runs only on some folders is
  respected where it runs. Files at the repo's root count as one folder of their own. GitHub shows a
  renamed file by its new path alone and doesn't list every file of a large PR, so a PR that renames
  a file or whose files GitHub doesn't all list can't pass on the folder rule, and a merged PR like
  that never counts as one that changed only one folder
- GitHub says it can merge
- the repo allows at least one merge method

A check still running is a wait, not a refusal: when the running checks are all that stands
between the PR and merging, the script exits 3 so the caller checks again later.

Then it merges with the repo's allowed method (squash first) and `--match-head-commit`, so a push in
the moment between checking and merging fails at GitHub instead of merging an unchecked head. It is
the only path agents merge through, so `settings.json` can permit this one command without
permitting `gh pr merge`.

Usage:
  merge.py <pr-number> --repo OWNER/NAME --head <40-hex SHA> [--check-only]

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
    "state,isDraft,author,headRefOid,mergeStateStatus,changedFiles,files,reviews,statusCheckRollup"
)
REPO_FIELDS = "squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed"
MERGED_PR_FIELDS = "number,changedFiles,files,statusCheckRollup"
# How many recent merged PRs show whether a repo runs CI anywhere. One that ran a check is enough to
# say it does, and then the folder rule decides whether CI was going to run on a head with no
# checks. Five keeps a repo that drops its CI to five merges by hand before the gate lets its PRs
# through again.
CI_HISTORY_SAMPLE = 5
# How many of a folder's most recent merged PRs that changed only that folder show whether CI runs
# on it, for a repo whose CI runs only on some folders. One that ran a check is enough to say it
# does, so a folder that gains CI refuses after its first checked PR, and a PR that ran a check for
# some other reason refuses rather than lets a head through. Three rather than one, so a single PR
# that CI happened to skip can't vouch for a folder; three rather than more, so a folder that drops
# its CI needs few merges by hand before the gate lets its PRs through again.
FOLDER_HISTORY_SAMPLE = 3
# How many merged PRs are read for both rules. Enough to find three PRs that changed only one folder
# for each folder of a busy repo, where most PRs change several.
MERGED_PRS_READ = 50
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


class _File(_Answer):
    # A renamed file's entry holds only its new path.
    path: str
    changeType: str


class _PullRequest(_Answer):
    state: str
    isDraft: bool
    author: _Author
    headRefOid: str
    mergeStateStatus: str
    changedFiles: int
    files: list[_File]
    reviews: list[_Review]
    statusCheckRollup: list[_Check] | None = None


class _MergedPullRequest(_Answer):
    number: int
    changedFiles: int
    files: list[_File]
    statusCheckRollup: list[_Check] | None = None


class _Repo(_Answer):
    squashMergeAllowed: bool
    mergeCommitAllowed: bool
    rebaseMergeAllowed: bool


# Domain types

# A path's first component. No directory can be named "/", so ROOT, the folder of a file at the
# repo's root, can't collide with a real one.
Folder = NewType("Folder", str)
ROOT = Folder("/")


@dataclass(frozen=True)
class AllFolders:
    """Every folder a PR changes, read from a file list GitHub gave in full."""

    folders: frozenset[Folder]


@dataclass(frozen=True)
class SomeFolders:
    """The folders GitHub's file list shows, which may miss some the PR changes.

    GitHub leaves out a large PR's files past its limit, and shows a renamed file by its new path
    alone, so the folder an unlisted file is in, or a renamed file left, is unknown.
    """

    seen: frozenset[Folder]
    listed: int
    changed: int
    renamed: int

    def __post_init__(self) -> None:
        assert self.listed < self.changed or self.renamed > 0, f"every folder is known in {self}"
        assert self.renamed <= self.listed, f"more renamed files than listed in {self}"
        assert len(self.seen) <= self.listed, f"more folders than listed files in {self}"


ChangedFolders = AllFolders | SomeFolders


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
    folders: ChangedFolders
    allowed_methods: tuple[MergeMethod, ...]

    def __post_init__(self) -> None:
        assert self.changed_files >= 0, f"GitHub reported {self.changed_files} changed files"

    def is_owners_own_pr_merged_by(self, viewer: GitHubLogin) -> bool:
        owner = self.repo.split("/")[0].lower()
        return self.author.lower() == owner and viewer.lower() == owner


@dataclass(frozen=True)
class MergedPr:
    number: int
    folders: ChangedFolders
    ran_checks: bool

    def changed_only(self, folder: Folder) -> bool:
        match self.folders:
            case AllFolders(folders):
                return folders == {folder}
            case SomeFolders():
                return False
            case _:
                assert_never(self.folders)


@dataclass(frozen=True)
class CiHistory:
    """The repo's most recent merged PRs, newest first."""

    prs: tuple[MergedPr, ...]

    def __post_init__(self) -> None:
        assert len(self.prs) <= MERGED_PRS_READ, f"read {len(self.prs)} merged PRs"

    @property
    def sampled(self) -> int:
        return len(self.prs[:CI_HISTORY_SAMPLE])

    @property
    def with_checks(self) -> int:
        return sum(1 for pr in self.prs[:CI_HISTORY_SAMPLE] if pr.ran_checks)

    @property
    def runs_no_ci(self) -> bool:
        return self.sampled > 0 and self.with_checks == 0


@dataclass(frozen=True)
class UncheckedFolder:
    """None of the folder's last few merged PRs that changed only that folder ran a check."""

    folder: Folder
    prs: tuple[int, ...]

    def __post_init__(self) -> None:
        assert len(self.prs) == FOLDER_HISTORY_SAMPLE, f"{self.folder} judged on {self.prs}"


@dataclass(frozen=True)
class CheckedFolder:
    """`pr`, one of the folder's last few merged PRs that changed only that folder, ran checks."""

    folder: Folder
    pr: int


@dataclass(frozen=True)
class ThinFolderHistory:
    """Too few of the merged PRs read changed only this folder to judge it."""

    folder: Folder
    found: int
    # How many merged PRs GitHub returned, which can be fewer than were asked for.
    read: int

    def __post_init__(self) -> None:
        assert self.found < FOLDER_HISTORY_SAMPLE, f"{self.folder} has enough history"
        assert self.found <= self.read, f"{self.folder} found in more PRs than were read"


FolderVerdict = UncheckedFolder | CheckedFolder | ThinFolderHistory


@dataclass(frozen=True)
class RepoWithoutCi:
    """None of the repo's last `sampled` merged PRs ran a check."""

    sampled: int


@dataclass(frozen=True)
class FoldersWithoutCi:
    folders: tuple[UncheckedFolder, ...]

    def __post_init__(self) -> None:
        assert self.folders, "no folder vouched for a head with no checks"


WithoutCi = RepoWithoutCi | FoldersWithoutCi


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
    # The folders the PR changes that CI may run on.
    folders: tuple[CheckedFolder | ThinFolderHistory, ...]


@dataclass(frozen=True)
class FoldersUnknown:
    """No checks ran, every folder GitHub shows went unchecked, but it may not show them all."""

    listed: int
    changed: int
    renamed: int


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
    | FoldersUnknown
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
        folders=_changed_folders(pr.files, pr.changedFiles),
        allowed_methods=tuple(methods),
    )


def parse_ci_history(raw: list[dict[str, Any]]) -> CiHistory:
    prs = [_MergedPullRequest.model_validate(item) for item in raw]
    return CiHistory(
        tuple(
            MergedPr(
                pr.number, _changed_folders(pr.files, pr.changedFiles), bool(pr.statusCheckRollup)
            )
            for pr in prs
        )
    )


def _changed_folders(files: list[_File], changed: int) -> ChangedFolders:
    seen = frozenset(folder_of(file.path) for file in files)
    renamed = sum(1 for file in files if file.changeType == "RENAMED")
    if len(files) < changed or renamed:
        return SomeFolders(seen, len(files), changed, renamed)
    return AllFolders(seen)


def folder_of(path: str) -> Folder:
    first, separator, _ = path.partition("/")
    return Folder(first) if separator else ROOT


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
) -> Verdict:
    """Judge the PR. `history` is read only for a head with no checks; None means it wasn't."""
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
        match judge_no_checks(state.folders, history):
            case NoChecks() | FoldersUnknown() as refusal:
                refusals.append(refusal)
            case RepoWithoutCi() | FoldersWithoutCi() as allowed:
                without_ci = allowed
            case unexpected:
                assert_never(unexpected)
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
    folders: ChangedFolders, history: CiHistory
) -> WithoutCi | NoChecks | FoldersUnknown:
    """Say whether CI was going to run on a head that ran no checks.

    Only the folder rule reads the PR's folders, so folders GitHub may not show all of refuse only
    where that rule finds no folder CI runs on.
    """
    if history.runs_no_ci:
        return RepoWithoutCi(history.sampled)
    match folders:
        case AllFolders(seen) | SomeFolders(seen):
            pass
        case _:
            assert_never(folders)
    unchecked: list[UncheckedFolder] = []
    failing: list[CheckedFolder | ThinFolderHistory] = []
    for verdict in judge_folders(seen, history):
        match verdict:
            case UncheckedFolder():
                unchecked.append(verdict)
            case CheckedFolder() | ThinFolderHistory():
                failing.append(verdict)
            case _:
                assert_never(verdict)
    if failing:
        return NoChecks(history.sampled, history.with_checks, tuple(failing))
    match folders:
        case SomeFolders(_, listed, changed, renamed):
            return FoldersUnknown(listed, changed, renamed)
        case AllFolders() if unchecked:
            return FoldersWithoutCi(tuple(unchecked))
        case AllFolders():
            return NoChecks(history.sampled, history.with_checks, ())
        case _:
            assert_never(folders)


def judge_folders(folders: frozenset[Folder], history: CiHistory) -> tuple[FolderVerdict, ...]:
    """Judge each folder by its most recent merged PRs that changed only that folder."""
    verdicts = tuple(_judge_folder(folder, history) for folder in sorted(folders))
    judged = [verdict.folder for verdict in verdicts]
    assert len(judged) == len(folders), f"judged {judged} for {sorted(folders)}"
    assert set(judged) == folders, f"judged {judged} for {sorted(folders)}"
    return verdicts


def _judge_folder(folder: Folder, history: CiHistory) -> FolderVerdict:
    only_this_folder = [pr for pr in history.prs if pr.changed_only(folder)]
    recent = only_this_folder[:FOLDER_HISTORY_SAMPLE]
    if len(recent) < FOLDER_HISTORY_SAMPLE:
        return ThinFolderHistory(folder, len(recent), len(history.prs))
    checked = [pr for pr in recent if pr.ran_checks]
    if checked:
        return CheckedFolder(folder, checked[0].number)
    return UncheckedFolder(folder, tuple(pr.number for pr in recent))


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
        case NoChecks(sampled=0, folders=folders):
            return (
                "no checks ran on the head, and the repo has no merged PR to show it runs no CI"
                + _describe_folders(folders)
            )
        case NoChecks(sampled, with_checks, folders):
            return (
                f"no checks ran on the head, though {with_checks} of the repo's last {sampled}"
                " merged PRs ran checks" + _describe_folders(folders)
            )
        case FoldersUnknown(listed, changed, renamed):
            return _describe_folders_unknown(listed, changed, renamed)
        case NotMergeable(merge_state):
            return f"GitHub says it can't merge yet ({merge_state})"
        case NoAllowedMethod():
            return "the repo allows no merge method"
        case _:
            assert_never(refusal)


def _describe_folders_unknown(listed: int, changed: int, renamed: int) -> str:
    reasons: list[str] = []
    ways: list[str] = []
    if listed < changed:
        reasons.append(f"GitHub lists {listed} of the {changed} files the PR changes")
        ways.append("split it into PRs small enough for GitHub to list every file")
    if renamed:
        noun = "file" if renamed == 1 else "files"
        reasons.append(
            f"the PR renames {renamed} {noun}, and GitHub shows a renamed file's new path alone"
        )
        ways.append("move the renames into a PR of their own")
    assert reasons, "folders judged unknown with every file listed and none renamed"
    return (
        f"no checks ran on the head, and the folders it changes can't all be known: "
        f"{'; '.join(reasons)}. To merge it, get CI to run on the head, or {' and '.join(ways)}"
    )


def _describe_folders(verdicts: tuple[CheckedFolder | ThinFolderHistory, ...]) -> str:
    """One indented line per folder CI may run on, under the line describe() gives NoChecks."""
    return "".join(f"\n  - {_describe_folder(verdict)}" for verdict in verdicts)


def _describe_folder(verdict: CheckedFolder | ThinFolderHistory) -> str:
    shown = _shown(verdict.folder)
    match verdict:
        case CheckedFolder(_, pr):
            return (
                f"{shown}: #{pr}, one of the last {FOLDER_HISTORY_SAMPLE} merged PRs that changed"
                f" only {shown}, ran checks, so CI runs on it; find out why it skipped this head"
            )
        case ThinFolderHistory(_, found, read):
            return (
                f"{shown}: found {found} PRs that changed only {shown} among the repo's last"
                f" {read} merged PRs, and {FOLDER_HISTORY_SAMPLE} are needed to show CI doesn't"
                " run there"
            )
        case _:
            assert_never(verdict)


def _shown(folder: Folder) -> str:
    return "the repo's root files" if folder == ROOT else folder


# GitHub calls


def gh(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=False)


@dataclass(frozen=True)
class Reading:
    state: PullRequestState
    viewer: GitHubLogin


def read_ci_history(repo: RepoSlug) -> CiHistory | ReadFailed:
    call = gh(
        "pr", "list", "-R", repo, "--state", "merged", "--limit", str(MERGED_PRS_READ),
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


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pr")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--head", required=True)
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
    verdict = judge(state, head, viewer, history)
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
        case FoldersWithoutCi(folders):
            shown = "; ".join(
                f"{_shown(f.folder)} ({', '.join(f'#{n}' for n in f.prs)})" for f in folders
            )
            print(
                "No checks ran on the head. Each folder it changes went unchecked in its last"
                f" {FOLDER_HISTORY_SAMPLE} PRs that changed only that folder: {shown}."
            )
        case _:
            assert_never(without_ci)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
