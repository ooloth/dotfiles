#!/usr/bin/env -S uv run --offline --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Tells a Claude Code session on the work laptop where the repos related to its folder's repo are
cloned.

The SessionStart hook in tools/claude/config/settings.json runs this on a fresh start, after /clear
and after compaction, however Claude Code was started. It skips resume, because the transcript
already holds what the first start added. It reads the hook's JSON on stdin and, on the work
laptop (COMPUTER=work), the space-separated FOLDER_PREFIX=RELATED_REPO pairs in
PRIVATE_RELATED_REPOS from private.env. A session whose folder name starts with a prefix is told
about that prefix's repo, looked for beside the current repo's main checkout. Related repos are
named in context rather than added with --add-dir, because a clone is a working checkout that may
be on any branch: adding it would load its CLAUDE.md and present its files as current, while a hint
lets the session check before relying on it.

Prints the hook's JSON: the hints as additionalContext, and anything wrong with the machine's
values as a systemMessage the user sees. Prints nothing when there is nothing to say.

Run with: printf '{"cwd": "%s"}' "$PWD" | uv run tools/claude/related_repos.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import NewType, assert_never

FolderPrefix = NewType("FolderPrefix", str)
RepoName = NewType("RepoName", str)

# Long enough for git on a busy machine, short enough not to hold up a session's start
GIT_TIMEOUT_SECONDS = 5


class Machine(Enum):
    PERSONAL = "personal"
    WORK = "work"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Pair:
    prefix: FolderPrefix
    repo: RepoName


@dataclass(frozen=True)
class Unset:
    pass


@dataclass(frozen=True)
class Pairs:
    pairs: tuple[Pair, ...]
    # Entries that aren't FOLDER_PREFIX=RELATED_REPO, kept to name them in a warning
    malformed: tuple[str, ...]


RepoMap = Unset | Pairs


@dataclass(frozen=True)
class Cloned:
    name: RepoName
    path: Path


@dataclass(frozen=True)
class NotCloned:
    name: RepoName
    path: Path


RelatedRepo = Cloned | NotCloned


@dataclass(frozen=True)
class Reply:
    context: str | None
    message: str | None


def parse_start(stdin: str) -> Path:
    """The folder the session starts in, from the hook's JSON, or exit saying what was expected."""
    try:
        payload = json.loads(stdin)
    except json.JSONDecodeError as error:
        raise SystemExit(
            f"related_repos.py: expected the hook's JSON with a cwd: {error}"
        ) from None
    cwd = payload.get("cwd") if isinstance(payload, dict) else None
    if not isinstance(cwd, str) or not cwd:
        raise SystemExit(f"related_repos.py: expected the hook's JSON with a cwd, got {stdin!r}")
    return Path(cwd)


def parse_machine(computer: str | None) -> Machine:
    """COMPUTER as tools/macos/utils.bash sets it: an Amp orb is never for work."""
    match computer:
        case "work":
            return Machine.WORK
        case "air" | "mini" | "orb":
            return Machine.PERSONAL
        case _:
            return Machine.UNKNOWN


def parse_repo_map(value: str | None) -> RepoMap:
    if value is None:
        return Unset()
    pairs: list[Pair] = []
    malformed: list[str] = []
    for entry in value.split():
        prefix, equals, repo = entry.partition("=")
        if equals and prefix and repo:
            pairs.append(Pair(FolderPrefix(prefix), RepoName(repo)))
        else:
            malformed.append(entry)
    return Pairs(tuple(pairs), tuple(malformed))


def org_folder(cwd: Path) -> Path:
    """The folder holding the current repo's main checkout, so every worktree of a repo gets the
    same answer, or the folder's parent outside a git repo."""
    try:
        result = subprocess.run(
            ["git", "-C", str(cwd), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return cwd.parent
    if result.returncode != 0:
        return cwd.parent
    return Path(result.stdout.strip()).parent.parent


def related_repos(cwd: Path, pairs: tuple[Pair, ...]) -> list[RelatedRepo]:
    matched = [pair.repo for pair in pairs if cwd.name.startswith(pair.prefix)]
    if not matched:
        return []
    org = org_folder(cwd)
    return [
        Cloned(name, org / name) if (org / name).is_dir() else NotCloned(name, org / name)
        for name in matched
    ]


def hint(repo: RelatedRepo) -> str:
    match repo:
        case Cloned(name=name, path=path):
            return (
                f"Related repo: `{name}` at `{path}`. It is a working checkout that may be on a"
                " feature branch or behind origin. To read origin's current default branch, run"
                " `git -C <path> fetch origin` and then `git -C <path> show origin/HEAD:<file>`."
                " Don't change its branch or files; to change that repo, add a worktree beside it."
            )
        case NotCloned(name=name, path=path):
            return f"Related repo: `{name}` is not cloned at `{path}`."
        case _:
            assert_never(repo)


def reply(cwd: Path, machine: Machine, repo_map: RepoMap) -> Reply:
    match machine:
        case Machine.PERSONAL:
            return Reply(None, None)
        case Machine.UNKNOWN:
            return Reply(
                None,
                "⚠️  COMPUTER is unset or unknown, so this session is told about no related repos",
            )
        case Machine.WORK:
            pass
        case _:
            assert_never(machine)
    match repo_map:
        case Unset():
            return Reply(
                None,
                "⚠️  PRIVATE_RELATED_REPOS is unset (see private.env.example), so no related repos"
                " are named",
            )
        case Pairs(pairs=pairs, malformed=malformed):
            hints = [hint(repo) for repo in related_repos(cwd, pairs)]
            message = (
                "⚠️  PRIVATE_RELATED_REPOS holds "
                + ", ".join(f'"{entry}"' for entry in malformed)
                + ", which is not FOLDER_PREFIX=RELATED_REPO, so it is skipped"
                if malformed
                else None
            )
            return Reply("\n".join(hints) if hints else None, message)
        case _:
            assert_never(repo_map)


def hook_output(answer: Reply) -> str:
    output: dict[str, object] = {}
    if answer.context is not None:
        output["hookSpecificOutput"] = {
            "hookEventName": "SessionStart",
            "additionalContext": answer.context,
        }
    if answer.message is not None:
        output["systemMessage"] = answer.message
    return json.dumps(output) if output else ""


def main() -> None:
    cwd = parse_start(sys.stdin.read())
    machine = parse_machine(os.environ.get("COMPUTER"))
    repo_map = parse_repo_map(os.environ.get("PRIVATE_RELATED_REPOS"))
    sys.stdout.write(hook_output(reply(cwd, machine, repo_map)))


if __name__ == "__main__":
    main()
