#!/usr/bin/env -S uv run --offline --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Tells a Claude Code session started in Orca where it may change files, and warns it when its
branch did not start from origin's default branch.

A session in Orca's chat is told it is there, so the global CLAUDE.md's rule for Orca's chat
applies. Every session in Orca is told it changes files only in a worktree that is not its repo's
main checkout, as the use-orca skill says. Then the hook reads the session's branch with read-only
git commands and warns, before any work starts, about a branch that carries commits that are on
the local default branch but not on origin's, or that has no commits of its own and is behind
origin's. Either one usually means the branch started from a local default branch, not from
origin's; the second also fits a branch made from origin's that origin has since moved past. So
the branch holds work that is not its own or files older than origin's, the session's CLAUDE.md
included.
The hook never fetches, because Orca fetches before it creates a worktree, and says so when it
could not check.

settings.json runs it as a SessionStart hook, with the hook input on stdin:
uv run --quiet --offline --script ~/Repos/ooloth/dotfiles/tools/claude/orca_chat_context.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import assert_never

CARRIED_LISTED_MAX = 5
ORIGIN_HEAD = "refs/remotes/origin/HEAD"


class OrcaSurface(Enum):
    CHAT = "chat"
    PANE = "pane"


@dataclass(frozen=True)
class NotInOrca:
    pass


@dataclass(frozen=True)
class OrcaSession:
    surface: OrcaSurface


type Session = NotInOrca | OrcaSession


@dataclass(frozen=True)
class DefaultBranch:
    """origin's default branch, as `origin/HEAD` names it, and the local branch of the same name."""

    local: str
    remote: str


@dataclass(frozen=True)
class Commit:
    short_hash: str
    subject: str


@dataclass(frozen=True)
class BranchSnapshot:
    """What git reports about a branch that is not the local default branch.

    `carried` lists the newest of the commits that are on the local default branch but not on
    origin's, and `carried_count` counts all of them. `own_count` counts commits on neither, and
    `behind_count` the commits on origin's default branch that the branch lacks.
    """

    default: DefaultBranch
    carried: tuple[Commit, ...]
    carried_count: int
    own_count: int
    behind_count: int


@dataclass(frozen=True)
class UnreadableInput:
    reason: str


@dataclass(frozen=True)
class NotARepository:
    pass


@dataclass(frozen=True)
class NoOrigin:
    pass


@dataclass(frozen=True)
class NoOriginHead:
    pass


@dataclass(frozen=True)
class OnDefaultBranch:
    pass


@dataclass(frozen=True)
class GitFailed:
    command: str
    stderr: str


type BranchReading = (
    UnreadableInput
    | NotARepository
    | NoOrigin
    | NoOriginHead
    | OnDefaultBranch
    | GitFailed
    | BranchSnapshot
)


@dataclass(frozen=True)
class BasedOnOrigin:
    pass


@dataclass(frozen=True)
class CarriesLocalOnlyCommits:
    default: DefaultBranch
    commits: tuple[Commit, ...]
    count: int

    def __post_init__(self) -> None:
        assert self.commits, "a carried-commits warning lists at least one commit"
        assert self.count >= len(self.commits), "the count covers every commit listed"


@dataclass(frozen=True)
class BehindWithNothingOwn:
    default: DefaultBranch
    behind: int

    def __post_init__(self) -> None:
        assert self.behind >= 1, "a branch warned as behind is behind by at least one commit"


type BaseFinding = BasedOnOrigin | CarriesLocalOnlyCommits | BehindWithNothingOwn


def assess_base(snapshot: BranchSnapshot) -> BaseFinding:
    """Carried commits come first: such a branch is not empty, and catching it up would not fix it."""
    if snapshot.carried_count > 0:
        return CarriesLocalOnlyCommits(
            default=snapshot.default, commits=snapshot.carried, count=snapshot.carried_count
        )
    if snapshot.own_count == 0 and snapshot.behind_count > 0:
        return BehindWithNothingOwn(default=snapshot.default, behind=snapshot.behind_count)
    return BasedOnOrigin()


def read_session(environment: Mapping[str, str]) -> Session:
    if environment.get("ORCA_AGENT_SESSION_ID"):
        return OrcaSession(OrcaSurface.CHAT)
    if environment.get("ORCA_PANE_KEY"):
        return OrcaSession(OrcaSurface.PANE)
    return NotInOrca()


def read_directory(hook_input: str) -> Path | UnreadableInput:
    try:
        parsed = json.loads(hook_input)
    except json.JSONDecodeError:
        return UnreadableInput("the hook input is not JSON")
    directory = parsed.get("cwd") if isinstance(parsed, dict) else None
    if not isinstance(directory, str) or not directory:
        return UnreadableInput("the hook input has no cwd")
    return Path(directory)


class GitCommandFailed(Exception):
    def __init__(self, command: str, stderr: str) -> None:
        super().__init__(command)
        self.command = command
        self.stderr = stderr


@dataclass(frozen=True)
class Git:
    """Read-only git commands in one directory. None of them refreshes the index, so a commit
    running in the same checkout at that moment never finds `index.lock` taken."""

    directory: Path

    def run(self, *args: str, allowed_exits: tuple[int, ...] = (0,)) -> tuple[int, str]:
        done = subprocess.run(
            ["git", "-C", str(self.directory), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode not in allowed_exits:
            raise GitCommandFailed(f"git {' '.join(args)}", done.stderr)
        return done.returncode, done.stdout.strip()

    def output(self, *args: str) -> str:
        return self.run(*args)[1]

    def count(self, *revisions: str) -> int:
        command = ("rev-list", "--count", *revisions)
        text = self.output(*command)
        if not text.isdigit():
            raise GitCommandFailed(f"git {' '.join(command)}", f"printed {text!r}, not a count")
        return int(text)


def read_branch(directory: Path) -> BranchReading:
    git = Git(directory)
    try:
        if not directory.is_dir():
            return NotARepository()
        inside, _ = git.run("rev-parse", "--is-inside-work-tree", allowed_exits=(0, 128))
        if inside != 0:
            return NotARepository()
        has_origin, _ = git.run("config", "--get", "remote.origin.url", allowed_exits=(0, 1))
        if has_origin != 0:
            return NoOrigin()
        has_head, remote = git.run(
            "symbolic-ref", "--quiet", "--short", ORIGIN_HEAD, allowed_exits=(0, 1)
        )
        if has_head != 0:
            return NoOriginHead()
        default = DefaultBranch(local=remote.removeprefix("origin/"), remote=remote)
        _, branch = git.run("symbolic-ref", "--quiet", "--short", "HEAD", allowed_exits=(0, 1))
        if branch == default.local:
            return OnDefaultBranch()
        return snapshot_branch(git, default)
    except GitCommandFailed as failure:
        return GitFailed(command=failure.command, stderr=failure.stderr)


def snapshot_branch(git: Git, default: DefaultBranch) -> BranchSnapshot:
    remote_ref = f"refs/remotes/{default.remote}"
    local_ref = f"refs/heads/{default.local}"
    has_local, _ = git.run("rev-parse", "--verify", "--quiet", local_ref, allowed_exits=(0, 1))
    behind_count = git.count(remote_ref, "^HEAD")
    if has_local != 0:
        return BranchSnapshot(
            default=default,
            carried=(),
            carried_count=0,
            own_count=git.count("HEAD", f"^{remote_ref}"),
            behind_count=behind_count,
        )
    has_fork, fork = git.run("merge-base", "HEAD", local_ref, allowed_exits=(0, 1))
    carried_count = git.count(fork, f"^{remote_ref}") if has_fork == 0 else 0
    carried = read_commits(git, fork, remote_ref) if carried_count > 0 else ()
    return BranchSnapshot(
        default=default,
        carried=carried,
        carried_count=carried_count,
        own_count=git.count("HEAD", f"^{remote_ref}", f"^{local_ref}"),
        behind_count=behind_count,
    )


def read_commits(git: Git, fork: str, remote_ref: str) -> tuple[Commit, ...]:
    text = git.output(
        "log", f"--max-count={CARRIED_LISTED_MAX}", "--format=%h%x00%s", fork, f"^{remote_ref}"
    )
    return tuple(
        Commit(short_hash=short_hash, subject=subject)
        for short_hash, subject in (line.split("\0", 1) for line in text.splitlines())
    )


def commits_noun(count: int) -> str:
    return "1 commit" if count == 1 else f"{count} commits"


COULD_NOT_CHECK = "Could not check whether this branch started from origin's default branch"


def describe_finding(finding: BaseFinding) -> list[str]:
    match finding:
        case BasedOnOrigin():
            return []
        case CarriesLocalOnlyCommits(default=default, commits=commits, count=count):
            listed = "; ".join(f"{commit.short_hash} {commit.subject}" for commit in commits)
            rest = count - len(commits)
            more = f"; and {rest} more" if rest > 0 else ""
            verb = "is" if count == 1 else "are"
            those = "that commit" if count == 1 else "those commits"
            return [
                f"This branch holds {commits_noun(count)} that {verb} on local {default.local} "
                f"but not on {default.remote}, so it was likely started from a local "
                f"{default.local} holding unpushed work: {listed}{more}. Before any other work, "
                f"tell the user and ask whether {those} belong"
                f"{'s' if count == 1 else ''} on this branch."
            ]
        case BehindWithNothingOwn(default=default, behind=behind):
            return [
                f"This branch has no commits of its own and is {commits_noun(behind)} behind "
                f"{default.remote}, so its files, the CLAUDE.md this session loaded included, "
                f"are older than {default.remote}. Before any other work, tell the user and "
                f"offer to run `git merge --ff-only {default.remote}`, then to start a new "
                "session here so it loads the current instructions."
            ]
        case _:
            assert_never(finding)


def describe_reading(reading: BranchReading) -> list[str]:
    match reading:
        case NotARepository() | NoOrigin() | OnDefaultBranch():
            return []
        case UnreadableInput(reason=reason):
            return [f"{COULD_NOT_CHECK}: {reason}."]
        case NoOriginHead():
            return [
                f"{COULD_NOT_CHECK}: origin/HEAD is not set. "
                "`git remote set-head origin --auto` sets it."
            ]
        case GitFailed(command=command, stderr=stderr):
            first_line = next(iter(stderr.strip().splitlines()), "no error message")
            return [f"{COULD_NOT_CHECK}: `{command}` failed: {first_line}"]
        case BranchSnapshot():
            return describe_finding(assess_base(reading))
        case _:
            assert_never(reading)


def describe_session(surface: OrcaSurface) -> list[str]:
    worktree_line = (
        "In Orca, a session changes files only in a worktree that is not its repo's main "
        "checkout, as the use-orca skill says."
    )
    match surface:
        case OrcaSurface.CHAT:
            return [
                "This session runs in Orca's chat (ORCA_AGENT_SESSION_ID is set).",
                worktree_line,
            ]
        case OrcaSurface.PANE:
            return [worktree_line]
        case _:
            assert_never(surface)


def main() -> None:
    match read_session(os.environ):
        case NotInOrca():
            return
        case OrcaSession(surface=surface):
            lines = describe_session(surface)
        case _ as session:
            assert_never(session)
    place = read_directory(sys.stdin.read())
    reading = place if isinstance(place, UnreadableInput) else read_branch(place)
    print("\n".join(lines + describe_reading(reading)))


if __name__ == "__main__":
    main()
