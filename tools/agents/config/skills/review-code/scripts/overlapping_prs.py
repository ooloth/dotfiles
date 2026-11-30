#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""List the other open PRs that change a file this PR changes, or add or delete files beside its own.

Another open PR may already fix what a review would flag in this one, or conflict with it on a
shared file when either merges. This reads every open PR in the repository, drafts and PRs against
other base branches included, and reports each one that shares a file with this PR. A rename counts
under both its old and its new path, on either side, and so does a copy's source where GitHub
gives it.

Two PRs can also break the merged tree without sharing a file: one deletes a package's
`__init__.py` in a folder where the other adds a test, or both add a migration or decision record
with the same number. So a PR that adds or deletes a file in a folder where this PR adds or deletes
one is reported too, with the folder and each side's files there. A rename counts as a delete in
its old folder and an add in its new one. Only the exact folder counts, never its parents, and a
folder where either side only modifies files is not reported.

Usage:
  overlapping_prs.py <pr-number> --repo OWNER/NAME

Exit codes:
  0  no other open PR, the stack parent aside, changes a file this PR changes, and none adds or
     deletes a file in a folder where this PR adds or deletes one
  1  at least one does; each is listed with the files and folders it shares
  2  the check could not be made, or GitHub's answer was cut short; stderr says why. Never read
     this as 0.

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
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import PurePosixPath
from typing import Any, NewType, NoReturn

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
    ADDED = "adds"
    DELETED = "deletes"
    MODIFIED = "modifies"


# GitHub's names for a file's change, in REST (`status`) and GraphQL (`changeType`). parse_rest_file
# splits a rename into a delete and an add, and counts a copy's source as a path it touches.
REST_KINDS = {
    "added": ChangeKind.ADDED,
    "copied": ChangeKind.ADDED,
    "removed": ChangeKind.DELETED,
    "modified": ChangeKind.MODIFIED,
    "changed": ChangeKind.MODIFIED,
    "unchanged": ChangeKind.MODIFIED,
}
GRAPHQL_KINDS = {
    "ADDED": ChangeKind.ADDED,
    "COPIED": ChangeKind.ADDED,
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


def membership_folders(changes: frozenset[FileChange]) -> frozenset[Folder]:
    """Every folder in which these changes add or delete a file."""
    return frozenset(c.folder for c in changes if c.kind is not ChangeKind.MODIFIED)


@dataclass(frozen=True)
class TargetPr:
    number: PrNumber
    base: str
    changes: frozenset[FileChange]

    @property
    def paths(self) -> frozenset[FilePath]:
        return frozenset(c.path for c in self.changes)


@dataclass(frozen=True)
class OpenPr:
    number: PrNumber
    title: str
    author: str
    is_draft: bool
    base: str
    head: str
    is_cross_repository: bool
    changes: frozenset[FileChange]

    @property
    def paths(self) -> frozenset[FilePath]:
        return frozenset(c.path for c in self.changes)

    def is_stack_parent_of(self, target: TargetPr) -> bool:
        """True when this PR's branch, in this repository, is the branch `target` is based on."""
        return not self.is_cross_repository and self.head == target.base


@dataclass(frozen=True)
class Overlap:
    pr: OpenPr
    shared_files: frozenset[FilePath]
    shared_folders: frozenset[Folder]


def parse_rest_file(number: int, f: dict[str, Any]) -> list[FileChange]:
    """One REST file entry as changes. A rename becomes a delete at its old path and an add; a copy
    adds its new path and keeps its source as a path it touches, without changing that folder."""
    path, status = FilePath(f["filename"]), f.get("status")
    if status == "renamed":
        old = f.get("previous_filename")
        if not old:
            cannot_check(f"GitHub listed a rename to {path} in #{number} without its old path.")
        return [FileChange(FilePath(old), ChangeKind.DELETED), FileChange(path, ChangeKind.ADDED)]
    if status not in REST_KINDS:
        cannot_check(f"GitHub gave {path} in #{number} the unknown status {status!r}.")
    source = f.get("previous_filename")
    if status == "copied" and source:
        return [
            FileChange(FilePath(source), ChangeKind.MODIFIED),
            FileChange(path, ChangeKind.ADDED),
        ]
    return [FileChange(path, REST_KINDS[status])]


def parse_graphql_file(number: int, node: dict[str, Any]) -> FileChange:
    """One GraphQL file node, which is never a rename: those are read from REST instead."""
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
        changes=rest_changes(repo, number, pr["changed_files"]),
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
            if any(f["changeType"] in {"RENAMED", "COPIED"} for f in files):
                changes = rest_changes(repo, number, len(files))
            else:
                changes = frozenset(parse_graphql_file(number, f) for f in files)
            prs.append(
                OpenPr(
                    number=PrNumber(number),
                    title=node["title"],
                    author=(node.get("author") or {}).get("login", "ghost"),
                    is_draft=node["isDraft"],
                    base=node["baseRefName"],
                    head=node["headRefName"],
                    is_cross_repository=node["isCrossRepository"],
                    changes=changes,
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


def find_overlaps(target: TargetPr, others: list[OpenPr]) -> list[Overlap]:
    target_folders = membership_folders(target.changes)
    candidates = (
        Overlap(
            pr=pr,
            shared_files=target.paths & pr.paths,
            shared_folders=target_folders & membership_folders(pr.changes),
        )
        for pr in others
        if pr.number != target.number and not pr.is_stack_parent_of(target)
    )
    overlaps = [o for o in candidates if o.shared_files or o.shared_folders]
    assert all(o.pr.number != target.number for o in overlaps), "target listed as its own overlap"
    assert all(o.shared_files or o.shared_folders for o in overlaps), "an overlap sharing nothing"
    assert not any(o.pr.is_stack_parent_of(target) for o in overlaps), "stack parent listed"
    return overlaps


def describe_side(changes: frozenset[FileChange], folder: Folder) -> str:
    """What one PR adds and deletes in a folder, such as "adds a.py, deletes b.py"."""
    parts = []
    for kind in (ChangeKind.ADDED, ChangeKind.DELETED):
        names = sorted(
            PurePosixPath(c.path).name for c in changes if c.folder == folder and c.kind is kind
        )
        if names:
            parts.append(f"{kind.value} {', '.join(names)}")
    return ", ".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pr", type=int)
    parser.add_argument("--repo", required=True)
    args = parser.parse_args()
    if "/" not in args.repo:
        cannot_check(f"--repo must be OWNER/NAME, not {args.repo!r}.")

    target = fetch_target(args.repo, args.pr)
    others = fetch_open_prs(args.repo, target.number)
    overlaps = find_overlaps(target, others)

    noun = "PR" if len(others) == 1 else "PRs"
    print(
        f"PR #{target.number} (base {target.base}) changes {len(target.paths)} paths. "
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
            "None of them changes a file this PR changes, and none adds or deletes a file in a "
            "folder where this PR adds or deletes one."
        )
        raise SystemExit(0)
    for o in sorted(overlaps, key=lambda o: o.pr.number):
        draft = ", draft" if o.pr.is_draft else ""
        print(f"#{o.pr.number} {o.pr.title} ({o.pr.author}{draft}, base {o.pr.base})")
        for path in sorted(o.shared_files):
            print(f"    {path}")
        for folder in sorted(o.shared_folders):
            name = "(repo root)" if folder == "." else folder
            print(
                f"    folder {name}: this PR {describe_side(target.changes, folder)}; "
                f"#{o.pr.number} {describe_side(o.pr.changes, folder)}"
            )
    raise SystemExit(1)


if __name__ == "__main__":
    main()
