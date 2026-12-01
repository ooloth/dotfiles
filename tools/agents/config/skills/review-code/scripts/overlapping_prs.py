#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""List the other open PRs that change a file this PR changes, or add or delete files beside its own.

Another open PR may already fix what a review would flag in this one, or conflict with it on a
shared file when either merges. This reads every open PR in the repository, drafts and PRs against
other base branches included, and reports each one that shares a file with this PR. A rename counts
under both its old and its new path, on either side, and so does a copy's source. GitHub has been
seen to list a file git detects as a copy as a plain `added` entry (ooloth/dotfiles commit
5ec227f4, read 2026-11-30), and then its source is not matched.

Two PRs can also break the merged tree without sharing a file: one deletes a package's
`__init__.py` in a folder where the other adds a test, or both add a migration or decision record
with the same number. So a folder where both PRs add or delete files is reported too, with each
side's files there, when either side deletes a file in it or both add files with the same leading
number (`017-a.md` and `17-b.md`; dates such as `2026-11-30` compare whole). Two PRs that each add
a file whose names cannot collide, such as changeset fragments, are not reported. A rename counts as
a delete in its old folder and an add in its new one. Only the exact folder counts, never its
parents: counting parents would match every add at the repository root against every other PR.

Usage:
  overlapping_prs.py <pr-number> --repo OWNER/NAME

Exit codes:
  0  no other open PR, the stack parent aside, shares a file or a folder as described above
  1  at least one does; each is listed with its author association and the files and folders it
     shares
  2  the check could not be made, GitHub's answer was cut short or malformed, or the script hit an
     error it did not expect; stderr says why. Never read this as 0 or 1.

Open PRs and their first 100 files each come from a paged GraphQL listing, and a second GraphQL
query pages through the rest of any PR with more. GraphQL gives a renamed or copied file's new path
only, so this PR's files, and those of any open PR that renames or copies a file, come from REST,
which also gives the old path. This PR is skipped in the listing. Every list, the listing included,
is compared with the count GitHub reports for it, so a short read is never reported as no overlap.

A PR whose head branch, in this repository, is this PR's base branch is the PR this one is stacked
on. Its changes are this PR's base, so sharing its files is expected and not an overlap. It is named
in the output, and a commit it gains after this PR forked is base_moved.py's to report.
"""

import argparse
import json
import re
import subprocess
import sys
import traceback
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import PurePosixPath
from typing import Any, NewType, NoReturn, assert_never

FilePath = NewType("FilePath", str)
Folder = NewType("Folder", str)  # "." for the repository root
PrNumber = NewType("PrNumber", int)

# Upper bounds on the paging loops. Past them the answer would be partial, so the check refuses.
MAX_PR_PAGES = 100  # 50 open PRs a page
MAX_FILE_PAGES = 30  # 100 files a page; GitHub lists at most 3000 files for a PR

OPEN_PRS_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(states: OPEN, first: 50, after: $cursor) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        number title isDraft baseRefName headRefName isCrossRepository
        author { login }
        authorAssociation
        files(first: 100) {
          totalCount
          pageInfo { hasNextPage endCursor }
          nodes { path changeType }
        }
      }
    }
  }
}
"""

PR_FILES_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      files(first: 100, after: $cursor) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes { path changeType }
      }
    }
  }
}
"""


def cannot_check(message: str) -> NoReturn:
    print(f"overlapping_prs: {message}", file=sys.stderr)
    raise SystemExit(2)


def gh_json(args: list[str]) -> Any:
    try:
        result = subprocess.run(["gh", *args], check=False, capture_output=True, text=True)
    except FileNotFoundError:
        cannot_check("gh is not installed or not on PATH.")
    if result.returncode != 0:
        shown = [a if not a.startswith("query=") else "query=…" for a in args]
        cannot_check(f"`gh {' '.join(shown)}` failed: {result.stderr.strip()}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as e:
        cannot_check(f"`gh {args[0]} {args[1]}` did not return JSON: {e}")


class ChangeKind(Enum):
    ADDED = auto()
    DELETED = auto()
    MODIFIED = auto()


# GitHub's names for a file's change, in REST (`status`) and GraphQL (`changeType`). parse_rest_file
# splits a rename into a delete and an add, and counts a copy's source as a path it touches. A
# PR whose GraphQL listing holds a rename or a copy is read from REST, so GraphQL never shows one.
NEEDS_REST = {"RENAMED", "COPIED"}
REST_KINDS = {
    "added": ChangeKind.ADDED,
    "removed": ChangeKind.DELETED,
    "modified": ChangeKind.MODIFIED,
    "changed": ChangeKind.MODIFIED,
    "unchanged": ChangeKind.MODIFIED,
}
GRAPHQL_KINDS = {
    "ADDED": ChangeKind.ADDED,
    "DELETED": ChangeKind.DELETED,
    "MODIFIED": ChangeKind.MODIFIED,
    "CHANGED": ChangeKind.MODIFIED,
}


@dataclass(frozen=True)
class FileChange:
    path: FilePath
    kind: ChangeKind

    @property
    def folder(self) -> Folder:
        return Folder(str(PurePosixPath(self.path).parent))


@dataclass(frozen=True)
class FolderSide:
    """The names of the files one PR adds and deletes in one folder."""

    added: frozenset[str]
    deleted: frozenset[str]


@dataclass(frozen=True)
class PrChanges:
    """A PR's changes, with the paths and the per-folder adds and deletes worked out once."""

    paths: frozenset[FilePath]
    by_folder: Mapping[Folder, FolderSide]

    @classmethod
    def of(cls, changes: frozenset[FileChange]) -> "PrChanges":
        added: dict[Folder, set[str]] = {}
        deleted: dict[Folder, set[str]] = {}
        for c in changes:
            match c.kind:
                case ChangeKind.ADDED:
                    added.setdefault(c.folder, set()).add(PurePosixPath(c.path).name)
                case ChangeKind.DELETED:
                    deleted.setdefault(c.folder, set()).add(PurePosixPath(c.path).name)
                case ChangeKind.MODIFIED:
                    pass
                case _:
                    assert_never(c.kind)
        by_folder = {
            f: FolderSide(frozenset(added.get(f, ())), frozenset(deleted.get(f, ())))
            for f in added.keys() | deleted.keys()
        }
        return cls(frozenset(c.path for c in changes), by_folder)


# A leading number such as "017" in "017-a.md", or "2026-11-30" in "2026-11-30-post.md".
LEADING_NUMBER = re.compile(r"^\d+(?:[-_.]\d+)*")


def leading_number(name: str) -> tuple[int, ...] | None:
    """The leading number of a file name, compared as integers so padding does not matter."""
    m = LEADING_NUMBER.match(name)
    return tuple(int(g) for g in re.split(r"[-_.]", m.group())) if m else None


@dataclass(frozen=True)
class Deletes:
    """A side deletes a file in the folder, which can break what the other side adds there."""


@dataclass(frozen=True)
class SameNumber:
    """Both sides add a file with this leading number, as two migrations or records might."""

    number: str


FolderRisk = Deletes | SameNumber


@dataclass(frozen=True)
class SharedFolder:
    folder: Folder
    ours: FolderSide
    theirs: FolderSide
    risk: FolderRisk


def shared_folder(folder: Folder, ours: FolderSide, theirs: FolderSide) -> SharedFolder | None:
    """The folder as an overlap when the two sides' adds and deletes there could collide. A shared
    number is named even beside a delete, since the delete already shows in each side's files."""
    their_numbers = {leading_number(n) for n in theirs.added} - {None}
    for name in sorted(ours.added):
        number = leading_number(name)
        if number in their_numbers:
            text = LEADING_NUMBER.match(name)
            assert text, "a name with a leading number matches the pattern"
            return SharedFolder(folder, ours, theirs, SameNumber(text.group()))
    if ours.deleted or theirs.deleted:
        return SharedFolder(folder, ours, theirs, Deletes())
    return None


@dataclass(frozen=True)
class TargetPr:
    number: PrNumber
    base: str
    file_count: int  # GitHub's changed_files, which counts a rename once
    changes: PrChanges


@dataclass(frozen=True)
class OpenPr:
    number: PrNumber
    title: str
    author: str
    association: str  # GitHub's authorAssociation, such as MEMBER or CONTRIBUTOR
    is_draft: bool
    base: str
    head: str
    is_cross_repository: bool
    changes: PrChanges

    def is_stack_parent_of(self, target: TargetPr) -> bool:
        """True when this PR's branch, in this repository, is the branch `target` is based on."""
        return not self.is_cross_repository and self.head == target.base


@dataclass(frozen=True)
class Overlap:
    pr: OpenPr
    shared_files: frozenset[FilePath]
    shared_folders: tuple[SharedFolder, ...]


def parse_rest_file(number: int, f: dict[str, Any]) -> list[FileChange]:
    """One REST file entry as changes. A rename becomes a delete at its old path and an add; a copy
    adds its new path and keeps its source as a path it touches, without changing that folder."""
    path, status = FilePath(f["filename"]), f.get("status")
    if status == "renamed":
        old = f.get("previous_filename")
        if not old:
            cannot_check(f"GitHub listed a rename to {path} in #{number} without its old path.")
        return [FileChange(FilePath(old), ChangeKind.DELETED), FileChange(path, ChangeKind.ADDED)]
    if status == "copied":
        source = f.get("previous_filename")
        if not source:
            cannot_check(f"GitHub listed a copy to {path} in #{number} without its source.")
        return [
            FileChange(FilePath(source), ChangeKind.MODIFIED),
            FileChange(path, ChangeKind.ADDED),
        ]
    if status not in REST_KINDS:
        cannot_check(f"GitHub gave {path} in #{number} the unknown status {status!r}.")
    return [FileChange(path, REST_KINDS[status])]


def parse_graphql_file(number: int, node: dict[str, Any]) -> FileChange:
    """One GraphQL file node, which is never a rename or a copy: those are read from REST."""
    kind = node.get("changeType")
    if kind not in GRAPHQL_KINDS:
        cannot_check(f"GitHub gave {node['path']} in #{number} the unknown change type {kind!r}.")
    return FileChange(FilePath(node["path"]), GRAPHQL_KINDS[kind])


def rest_changes(repo: str, number: int, expected: int) -> frozenset[FileChange]:
    """Every change a PR makes, a rename's old path included, read from REST."""
    changes: set[FileChange] = set()
    seen = 0
    for page in range(1, MAX_FILE_PAGES + 1):
        if seen == expected:
            break
        files = gh_json(["api", f"repos/{repo}/pulls/{number}/files?per_page=100&page={page}"])
        if not isinstance(files, list):
            cannot_check(f"GitHub's file list for #{number} was not a list.")
        for f in files:
            changes.update(parse_rest_file(number, f))
        seen += len(files)
        if len(files) < 100:
            break
    else:
        if seen != expected:
            cannot_check(f"#{number} has more than {MAX_FILE_PAGES * 100} files to page through.")
    if seen != expected:
        cannot_check(f"GitHub listed {seen} files for #{number} but says it changes {expected}.")
    return frozenset(changes)


def fetch_target(repo: str, number: int) -> TargetPr:
    pr = gh_json(["api", f"repos/{repo}/pulls/{number}"])
    return TargetPr(
        number=PrNumber(pr["number"]),
        base=pr["base"]["ref"],
        file_count=pr["changed_files"],
        changes=PrChanges.of(rest_changes(repo, number, pr["changed_files"])),
    )


def graphql(query: str, variables: dict[str, str | int | None]) -> Any:
    args = ["api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        if value is None:
            continue
        flag = "-F" if isinstance(value, int) else "-f"
        args += [flag, f"{key}={value}"]
    data = gh_json(args)
    if data.get("errors"):
        cannot_check(f"GitHub's GraphQL API returned errors: {data['errors']}")
    return data["data"]["repository"]


def graphql_paths(owner: str, name: str, number: int, first_page: dict[str, Any]) -> list[Any]:
    """Every file node of an open PR, following the files connection past its first page."""
    page, nodes, pages = first_page, list(first_page["nodes"]), 1
    while page["pageInfo"]["hasNextPage"]:
        if pages == MAX_FILE_PAGES:
            cannot_check(f"#{number} has more than {MAX_FILE_PAGES * 100} files to page through.")
        pages += 1
        variables = {"owner": owner, "name": name, "number": number}
        repo_data = graphql(PR_FILES_QUERY, {**variables, "cursor": page["pageInfo"]["endCursor"]})
        page = repo_data["pullRequest"]["files"]
        nodes += page["nodes"]
    if len(nodes) != first_page["totalCount"]:
        cannot_check(
            f"GitHub listed {len(nodes)} files for #{number} "
            f"but says it changes {first_page['totalCount']}."
        )
    return nodes


def fetch_open_prs(repo: str, skip: PrNumber) -> list[OpenPr]:
    """Every open PR but `skip`, with the changes each one makes."""
    owner, name = repo.split("/", 1)
    prs: list[OpenPr] = []
    listed = 0
    cursor: str | None = None
    for _ in range(MAX_PR_PAGES):
        page = graphql(OPEN_PRS_QUERY, {"owner": owner, "name": name, "cursor": cursor})
        connection = page["pullRequests"]
        listed += len(connection["nodes"])
        for node in connection["nodes"]:
            number = node["number"]
            if number == skip:
                continue
            files = graphql_paths(owner, name, number, node["files"])
            if any(f.get("changeType") in NEEDS_REST for f in files):
                changes = rest_changes(repo, number, len(files))
            else:
                changes = frozenset(parse_graphql_file(number, f) for f in files)
            prs.append(
                OpenPr(
                    number=PrNumber(number),
                    title=node["title"],
                    author=(node.get("author") or {}).get("login", "ghost"),
                    association=node.get("authorAssociation") or "UNKNOWN",
                    is_draft=node["isDraft"],
                    base=node["baseRefName"],
                    head=node["headRefName"],
                    is_cross_repository=node["isCrossRepository"],
                    changes=PrChanges.of(changes),
                )
            )
        if not connection["pageInfo"]["hasNextPage"]:
            if listed != connection["totalCount"]:
                cannot_check(
                    f"GitHub listed {listed} open PRs but says there are "
                    f"{connection['totalCount']}. A PR may have opened or closed while reading."
                )
            return prs
        cursor = connection["pageInfo"]["endCursor"]
    cannot_check(f"{repo} has more than {MAX_PR_PAGES * 50} open PRs to page through.")


def shared_folders(ours: PrChanges, theirs: PrChanges) -> tuple[SharedFolder, ...]:
    candidates = (
        shared_folder(f, ours.by_folder[f], theirs.by_folder[f])
        for f in sorted(ours.by_folder.keys() & theirs.by_folder.keys())
    )
    return tuple(s for s in candidates if s is not None)


def find_overlaps(target: TargetPr, others: list[OpenPr]) -> list[Overlap]:
    candidates = (
        Overlap(
            pr=pr,
            shared_files=target.changes.paths & pr.changes.paths,
            shared_folders=shared_folders(target.changes, pr.changes),
        )
        for pr in others
        if pr.number != target.number and not pr.is_stack_parent_of(target)
    )
    overlaps = [o for o in candidates if o.shared_files or o.shared_folders]
    assert all(o.pr.number != target.number for o in overlaps), "target listed as its own overlap"
    assert all(o.shared_files or o.shared_folders for o in overlaps), "an overlap sharing nothing"
    assert not any(o.pr.is_stack_parent_of(target) for o in overlaps), "stack parent listed"
    return overlaps


def describe_side(side: FolderSide) -> str:
    """What one PR adds and deletes in a folder, such as "adds a.py, deletes b.py"."""
    parts = [
        f"{verb} {', '.join(sorted(names))}"
        for verb, names in (("adds", side.added), ("deletes", side.deleted))
        if names
    ]
    return ", ".join(parts)


def describe_risk(risk: FolderRisk) -> str:
    match risk:
        case Deletes():
            return ""
        case SameNumber(number):
            return f" (both add number {number})"
        case _:
            assert_never(risk)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("pr", type=int, help="the PR to check, by number")
    parser.add_argument("--repo", required=True, help="the repository, as OWNER/NAME")
    args = parser.parse_args()
    if "/" not in args.repo:
        cannot_check(f"--repo must be OWNER/NAME, not {args.repo!r}.")

    target = fetch_target(args.repo, args.pr)
    others = fetch_open_prs(args.repo, target.number)
    overlaps = find_overlaps(target, others)

    noun = "PR" if len(others) == 1 else "PRs"
    files = "file" if target.file_count == 1 else "files"
    print(
        f"PR #{target.number} (base {target.base}) changes {target.file_count} {files}. "
        f"Checked {len(others)} other open {noun}."
    )
    for parent in (pr for pr in others if pr.is_stack_parent_of(target)):
        print(
            f"Not counted: #{parent.number}, the PR this one is stacked on (its branch "
            f"{parent.head} is this PR's base)."
        )
    print()
    if not overlaps:
        print(
            "None of the counted PRs changes a file this PR changes, and none adds or deletes "
            "files beside this PR's in a way that could collide."
        )
        raise SystemExit(0)
    for o in sorted(overlaps, key=lambda o: o.pr.number):
        draft = ", draft" if o.pr.is_draft else ""
        who = f"{o.pr.author}, {o.pr.association.lower()}{draft}"
        print(f"#{o.pr.number} {o.pr.title} ({who}, base {o.pr.base})")
        for path in sorted(o.shared_files):
            print(f"    {path}")
        for s in o.shared_folders:
            name = "(repo root)" if s.folder == "." else s.folder
            print(
                f"    folder {name}: this PR {describe_side(s.ours)}; "
                f"#{o.pr.number} {describe_side(s.theirs)}{describe_risk(s.risk)}"
            )
    raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001 - any surprise means the check could not be made
        traceback.print_exc()
        cannot_check(f"unexpected {type(e).__name__}: {e}")
