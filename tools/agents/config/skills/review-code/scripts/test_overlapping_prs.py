"""Black-box tests for overlapping_prs.py.

The script runs as a subprocess, never imported, so it stays a single file. A fake `gh` on PATH
answers from a table of canned responses, so no test can reach GitHub. A GraphQL call is keyed by
its variables, leaving out the query text; any other call by its arguments joined with spaces.

Run:
  bash scripts/checks/tests.bash tools/agents/config/skills/review-code/scripts/test_overlapping_prs.py
"""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, assert_never

import pytest

SCRIPT = Path(__file__).with_name("overlapping_prs.py")
OWNER, NAME = "octo", "widgets"
REPO = f"{OWNER}/{NAME}"
TARGET = 7

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
table = json.load(open(os.environ["GH_TABLE"]))
args = sys.argv[1:]
if args[:2] == ["api", "graphql"]:
    pairs, i = [], 2
    while i < len(args):
        if args[i] in ("-f", "-F"):
            if not args[i + 1].startswith("query="):
                pairs.append(args[i + 1])
            i += 2
        else:
            i += 1
    key = "graphql " + " ".join(sorted(pairs))
else:
    key = " ".join(args)
if key not in table:
    print(f"HTTP 404: Not Found ({key})", file=sys.stderr)
    sys.exit(1)
print(json.dumps(table[key]))
"""


@dataclass(frozen=True)
class Added:
    path: str


@dataclass(frozen=True)
class Deleted:
    path: str


@dataclass(frozen=True)
class Copied:
    source: str | None  # None when GitHub gives no source path
    path: str


@dataclass(frozen=True)
class RenamedWithoutSource:
    """A rename GitHub lists without its old path."""

    path: str


@dataclass(frozen=True)
class NoChangeType:
    """A file GitHub lists with no change kind at all."""

    path: str


@dataclass(frozen=True)
class OtherKind:
    """A file whose change kind GitHub names with a value the script does not know."""

    path: str
    rest_status: str
    gql_change_type: str


# A file is a modified path, an (old path, new path) pair for a rename, or an added, deleted,
# copied, unknown-kind or malformed file.
File = (
    str
    | tuple[str, str]
    | Added
    | Deleted
    | Copied
    | OtherKind
    | RenamedWithoutSource
    | NoChangeType
)


def rest_file(f: File) -> dict[str, Any]:
    match f:
        case (old, new):
            return {"filename": new, "previous_filename": old, "status": "renamed"}
        case Added(path):
            return {"filename": path, "status": "added"}
        case Deleted(path):
            return {"filename": path, "status": "removed"}
        case Copied(source, path):
            return {"filename": path, "previous_filename": source, "status": "copied"}
        case OtherKind(path, rest_status, _):
            return {"filename": path, "status": rest_status}
        case RenamedWithoutSource(path):
            return {"filename": path, "status": "renamed"}
        case NoChangeType(path):
            return {"filename": path}
        case str(path):
            return {"filename": path, "status": "modified"}
        case _:
            assert_never(f)


def gql_file(f: File) -> dict[str, Any]:
    match f:
        case (_, new):
            return {"path": new, "changeType": "RENAMED"}
        case Added(path):
            return {"path": path, "changeType": "ADDED"}
        case Deleted(path):
            return {"path": path, "changeType": "DELETED"}
        case Copied(_, path):
            return {"path": path, "changeType": "COPIED"}
        case OtherKind(path, _, gql_change_type):
            return {"path": path, "changeType": gql_change_type}
        case RenamedWithoutSource(path):
            return {"path": path, "changeType": "RENAMED"}
        case NoChangeType(path):
            return {"path": path}
        case str(path):
            return {"path": path, "changeType": "MODIFIED"}
        case _:
            assert_never(f)


def files_page(files: Sequence[File], *, total: int, cursor: str | None = None) -> dict[str, Any]:
    return {
        "totalCount": total,
        "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor},
        "nodes": [gql_file(f) for f in files],
    }


@pytest.fixture(scope="module")
def fake_gh_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The fake `gh`, written once for the module into a folder then made read-only, so no test
    can change what the others run."""
    folder = tmp_path_factory.mktemp("bin")
    gh = folder / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    folder.chmod(0o555)
    return folder


class Harness:
    def __init__(self, tmp_path: Path, bin_dir: Path) -> None:
        self.table_path = tmp_path / "table.json"
        self.table: dict[str, Any] = {}
        self.pr_pages: list[list[dict[str, Any]]] = [[]]
        self.pr_total: int | None = None  # what GitHub reports; the number listed when None
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "GH_TABLE": str(self.table_path),
        }

    def target(
        self, files: Sequence[File], *, changed_files: int | None = None, base: str = "trunk"
    ) -> None:
        self.table[f"api repos/{REPO}/pulls/{TARGET}"] = {
            "number": TARGET,
            "base": {"ref": base},
            "changed_files": len(files) if changed_files is None else changed_files,
        }
        self.table[f"api repos/{REPO}/pulls/{TARGET}/files?per_page=100&page=1"] = [
            rest_file(f) for f in files
        ]

    def open_pr(
        self,
        number: int,
        files: Sequence[File],
        *,
        draft: bool = False,
        page: int = 0,
        more_files: Sequence[File] = (),
        total: int | None = None,
        serve_more: bool = True,
        head: str | None = None,
        cross_repository: bool = False,
        association: str = "MEMBER",
    ) -> None:
        """Add an open PR to the listing. `more_files` arrive on a second page of its files."""
        everything = [*files, *more_files]
        count = len(everything) if total is None else total
        node = {
            "number": number,
            "title": f"Change {number}",
            "isDraft": draft,
            "baseRefName": "trunk",
            "headRefName": head or f"branch-{number}",
            "isCrossRepository": cross_repository,
            "author": {"login": "alice"},
            "authorAssociation": association,
            "files": files_page(files, total=count, cursor="f2" if more_files else None),
        }
        while len(self.pr_pages) <= page:
            self.pr_pages.append([])
        self.pr_pages[page].append(node)
        if more_files and serve_more:
            key = f"graphql cursor=f2 name={NAME} number={number} owner={OWNER}"
            self.table[key] = {
                "data": {
                    "repository": {"pullRequest": {"files": files_page(more_files, total=count)}}
                }
            }
        if any(gql_file(f).get("changeType") in {"RENAMED", "COPIED"} for f in everything):
            self.table[f"api repos/{REPO}/pulls/{number}/files?per_page=100&page=1"] = [
                rest_file(f) for f in everything
            ]

    def run(self, *, drop: Sequence[str] = ()) -> subprocess.CompletedProcess[str]:
        """Run the script. `drop` names table keys to leave out, so the call they answer fails."""
        listed = sum(len(nodes) for nodes in self.pr_pages)
        for i, nodes in enumerate(self.pr_pages):
            cursor = f" cursor=p{i}" if i else ""
            last = i == len(self.pr_pages) - 1
            self.table[f"graphql{cursor} name={NAME} owner={OWNER}"] = {
                "data": {
                    "repository": {
                        "pullRequests": {
                            "totalCount": listed if self.pr_total is None else self.pr_total,
                            "pageInfo": {
                                "hasNextPage": not last,
                                "endCursor": None if last else f"p{i + 1}",
                            },
                            "nodes": nodes,
                        }
                    }
                }
            }
        table = {k: v for k, v in self.table.items() if k not in drop}
        self.table_path.write_text(json.dumps(table))
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(TARGET), "--repo", REPO],
            check=False,
            capture_output=True,
            text=True,
            env=self.env,
        )


@pytest.fixture
def h(tmp_path: Path, fake_gh_dir: Path) -> Harness:
    return Harness(tmp_path, fake_gh_dir)


def listed(stdout: str) -> set[int]:
    return {int(line.split()[0][1:]) for line in stdout.splitlines() if line.startswith("#")}


def test_no_shared_file_exits_0_and_says_how_many_prs_were_checked(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, ["lib.py"])
    h.open_pr(9, ["docs.md"])
    result = h.run()
    assert result.returncode == 0, result.stderr
    assert "Checked 2 other open PRs" in result.stdout
    assert listed(result.stdout) == set()


def test_a_pr_sharing_one_file_exits_1_and_names_it(h: Harness) -> None:
    h.target(["app.py", "lib.py"])
    h.open_pr(8, ["lib.py", "other.py"])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "#8 Change 8 (alice, member, base trunk)" in result.stdout
    assert "    lib.py" in result.stdout
    assert "other.py" not in result.stdout


def test_only_prs_that_share_a_file_are_listed_with_every_shared_file(h: Harness) -> None:
    h.target(["a.py", "b.py", "c.py"])
    h.open_pr(8, ["a.py", "b.py"])
    h.open_pr(9, ["z.py"])
    result = h.run()
    assert listed(result.stdout) == {8}
    assert "    a.py" in result.stdout and "    b.py" in result.stdout


def test_an_overlapping_draft_is_listed_and_marked_draft(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, ["app.py"], draft=True)
    result = h.run()
    assert "#8 Change 8 (alice, member, draft, base trunk)" in result.stdout


def test_the_target_pr_is_not_listed_as_its_own_overlap(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(TARGET, ["app.py"])
    h.open_pr(8, ["lib.py"])
    result = h.run()
    assert result.returncode == 0, result.stdout
    assert "Checked 1 other open PR" in result.stdout


def test_a_pr_editing_the_old_path_of_a_file_the_target_renames_is_listed(h: Harness) -> None:
    h.target([("old.py", "new.py")])
    h.open_pr(8, ["old.py"])
    result = h.run()
    assert listed(result.stdout) == {8}
    assert "    old.py" in result.stdout


def test_a_pr_renaming_a_file_the_target_edits_is_listed(h: Harness) -> None:
    h.target(["old.py"])
    h.open_pr(8, [("old.py", "new.py")])
    result = h.run()
    assert listed(result.stdout) == {8}


def test_an_overlapping_pr_on_the_second_page_of_open_prs_is_listed(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, ["lib.py"])
    h.open_pr(9, ["app.py"], page=1)
    result = h.run()
    assert listed(result.stdout) == {9}
    assert "Checked 2 other open PRs" in result.stdout


def test_a_shared_file_on_the_second_page_of_a_prs_files_is_found(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, ["lib.py"], more_files=["app.py"])
    result = h.run()
    assert listed(result.stdout) == {8}


def test_a_file_list_shorter_than_its_count_exits_2_naming_the_pr(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, ["lib.py"], total=5)
    result = h.run()
    assert result.returncode == 2
    assert "listed 1 files for #8 but says it changes 5" in result.stderr


def test_a_target_file_list_shorter_than_changed_files_exits_2(h: Harness) -> None:
    h.target(["app.py"], changed_files=5)
    h.open_pr(8, ["lib.py"])
    result = h.run()
    assert result.returncode == 2
    assert f"#{TARGET}" in result.stderr


def test_a_failing_gh_call_exits_2_quoting_the_error(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, ["app.py"])
    result = h.run(drop=[f"graphql name={NAME} owner={OWNER}"])
    assert result.returncode == 2
    assert "HTTP 404" in result.stderr


def test_a_target_pr_that_does_not_exist_exits_2(h: Harness) -> None:
    h.open_pr(8, ["app.py"])
    result = h.run()
    assert result.returncode == 2
    assert result.stdout == ""


def test_an_open_pr_listing_shorter_than_its_count_exits_2(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, ["lib.py"])
    h.pr_total = 3
    result = h.run()
    assert result.returncode == 2
    assert "listed 1 open PRs but says there are 3" in result.stderr


def test_a_target_with_exactly_100_files_is_read_from_one_page(h: Harness) -> None:
    h.target([f"f{i}.py" for i in range(100)])
    h.open_pr(8, ["f42.py"])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert listed(result.stdout) == {8}


def test_the_target_is_not_paged_through_in_the_open_pr_listing(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(TARGET, ["app.py"], more_files=["x.py"], serve_more=False)
    h.open_pr(8, ["app.py"])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert listed(result.stdout) == {8}


def test_the_pr_the_target_is_stacked_on_is_named_but_not_an_overlap(h: Harness) -> None:
    h.target(["app.py"], base="parent-branch")
    h.open_pr(8, ["app.py"], head="parent-branch")
    result = h.run()
    assert result.returncode == 0, result.stdout
    assert listed(result.stdout) == set()
    assert "Not counted: #8, the PR this one is stacked on" in result.stdout


def test_a_fork_pr_whose_branch_shares_the_base_name_is_still_an_overlap(h: Harness) -> None:
    h.target(["app.py"], base="parent-branch")
    h.open_pr(8, ["app.py"], head="parent-branch", cross_repository=True)
    result = h.run()
    assert result.returncode == 1, result.stdout
    assert listed(result.stdout) == {8}


def test_another_pr_beside_the_stack_parent_is_still_an_overlap(h: Harness) -> None:
    h.target(["app.py"], base="parent-branch")
    h.open_pr(8, ["app.py"], head="parent-branch")
    h.open_pr(9, ["app.py"])
    result = h.run()
    assert result.returncode == 1, result.stdout
    assert listed(result.stdout) == {9}


def test_a_pr_deleting_a_file_beside_one_the_target_adds_exits_1_naming_the_folder(
    h: Harness,
) -> None:
    h.target([Added("pkg/tests/test_x.py")])
    h.open_pr(8, [Deleted("pkg/tests/__init__.py")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert listed(result.stdout) == {8}
    assert "    folder pkg/tests: this PR adds test_x.py; #8 deletes __init__.py" in result.stdout


def test_two_prs_adding_files_with_one_number_to_a_folder_are_listed(h: Harness) -> None:
    h.target([Added("adrs/043_a.md")])
    h.open_pr(8, [Added("adrs/043_b.md")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert (
        "    folder adrs: this PR adds 043_a.md; #8 adds 043_b.md (both add number 043)"
        in result.stdout
    )


def test_a_pr_renaming_a_file_out_of_a_folder_the_target_adds_to_is_listed(h: Harness) -> None:
    h.target([Added("pkg/new.py")])
    h.open_pr(8, [("pkg/old.py", "elsewhere/old.py")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "    folder pkg: this PR adds new.py; #8 deletes old.py" in result.stdout


def test_a_target_rename_counts_as_an_add_in_its_new_folder(h: Harness) -> None:
    h.target([("old/a.py", "pkg/a.py")])
    h.open_pr(8, [Deleted("pkg/b.py")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "    folder pkg: this PR adds a.py; #8 deletes b.py" in result.stdout


def test_a_delete_at_the_repo_root_beside_an_add_is_listed_as_the_root(h: Harness) -> None:
    h.target([Added("a.toml")])
    h.open_pr(8, [Deleted("b.toml")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "    folder (repo root): this PR adds a.toml; #8 deletes b.toml" in result.stdout


def test_adds_at_the_repo_root_whose_names_cannot_collide_are_not_listed(h: Harness) -> None:
    h.target([Added("a.toml")])
    h.open_pr(8, [Added("b.toml")])
    result = h.run()
    assert result.returncode == 0, result.stdout


def test_fragment_files_added_to_one_folder_are_not_listed(h: Harness) -> None:
    h.target([Added(".changeset/witty-mirrors-grin.md")])
    h.open_pr(8, [Added(".changeset/few-parts-crash.md")])
    h.open_pr(9, [Added(".changeset/beige-planes-battle.md")])
    result = h.run()
    assert result.returncode == 0, result.stdout
    assert listed(result.stdout) == set()


def test_numbers_written_with_different_padding_collide(h: Harness) -> None:
    h.target([Added("docs/decisions/017-a.md")])
    h.open_pr(8, [Added("docs/decisions/17-b.md")])
    result = h.run()
    assert result.returncode == 1, result.stdout
    assert "(both add number 017)" in result.stdout


def test_date_prefixed_files_on_different_dates_do_not_collide(h: Harness) -> None:
    h.target([Added("posts/2026-11-30-a.md")])
    h.open_pr(8, [Added("posts/2026-12-01-b.md")])
    result = h.run()
    assert result.returncode == 0, result.stdout


def test_a_target_deleting_a_file_beside_another_prs_add_is_listed(h: Harness) -> None:
    h.target([Deleted("pkg/__init__.py")])
    h.open_pr(8, [Added("pkg/b.py")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "    folder pkg: this PR deletes __init__.py; #8 adds b.py" in result.stdout


def test_a_rename_within_one_folder_counts_as_a_delete_there(h: Harness) -> None:
    h.target([Added("pkg/new.py")])
    h.open_pr(8, [("pkg/a.py", "pkg/b.py")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "    folder pkg: this PR adds new.py; #8 adds b.py, deletes a.py" in result.stdout


def test_a_pr_sharing_a_file_and_a_folder_prints_both(h: Harness) -> None:
    h.target(["app.py", Added("pkg/new.py")])
    h.open_pr(8, ["app.py", Deleted("pkg/old.py")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "    app.py" in result.stdout
    assert "    folder pkg: this PR adds new.py; #8 deletes old.py" in result.stdout


def test_each_listed_pr_shows_its_author_association(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, ["app.py"], association="CONTRIBUTOR")
    result = h.run()
    assert "#8 Change 8 (alice, contributor, base trunk)" in result.stdout


def test_a_pr_only_modifying_a_file_in_a_folder_the_target_adds_to_is_not_listed(
    h: Harness,
) -> None:
    h.target([Added("pkg/new.py")])
    h.open_pr(8, ["pkg/existing.py"])
    result = h.run()
    assert result.returncode == 0, result.stdout
    assert listed(result.stdout) == set()


def test_a_pr_adding_to_a_folder_the_target_only_modifies_in_is_not_listed(h: Harness) -> None:
    h.target(["pkg/existing.py"])
    h.open_pr(8, [Added("pkg/new.py")])
    result = h.run()
    assert result.returncode == 0, result.stdout


def test_a_delete_in_a_parent_folder_of_the_targets_add_is_not_listed(h: Harness) -> None:
    h.target([Added("pkg/tests/test_x.py")])
    h.open_pr(8, [Deleted("pkg/__init__.py")])
    result = h.run()
    assert result.returncode == 0, result.stdout


def test_an_unknown_change_kind_exits_2_naming_it(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, [OtherKind("lib.py", "teleported", "TELEPORTED")])
    result = h.run()
    assert result.returncode == 2
    assert "TELEPORTED" in result.stderr


def test_an_unknown_rest_status_on_the_target_exits_2_naming_it(h: Harness) -> None:
    h.target([OtherKind("app.py", "teleported", "TELEPORTED")])
    h.open_pr(8, ["lib.py"])
    result = h.run()
    assert result.returncode == 2
    assert "teleported" in result.stderr


def test_the_stack_parent_adding_files_in_the_targets_folder_is_not_counted(h: Harness) -> None:
    h.target([Added("pkg/a.py")], base="parent-branch")
    h.open_pr(8, [Deleted("pkg/b.py")], head="parent-branch")
    result = h.run()
    assert result.returncode == 0, result.stdout
    assert listed(result.stdout) == set()


def test_a_pr_copying_a_file_the_target_edits_is_listed(h: Harness) -> None:
    h.target(["src.py"])
    h.open_pr(8, [Copied("src.py", "dst.py")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert listed(result.stdout) == {8}
    assert "    src.py" in result.stdout


def test_a_pr_editing_the_source_of_a_file_the_target_copies_is_listed(h: Harness) -> None:
    h.target([Copied("src.py", "dst.py")])
    h.open_pr(8, ["src.py"])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert listed(result.stdout) == {8}
    assert "    src.py" in result.stdout


def test_a_copy_out_of_a_folder_is_not_a_delete_there(h: Harness) -> None:
    h.target([Added("pkg/new.py")])
    h.open_pr(8, [Copied("pkg/a.py", "other/b.py")])
    result = h.run()
    assert result.returncode == 0, result.stdout


def test_a_copy_into_a_folder_is_an_add_there(h: Harness) -> None:
    h.target([Deleted("dst/x.py")])
    h.open_pr(8, [Copied("src/a.py", "dst/b.py")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "    folder dst: this PR deletes x.py; #8 adds b.py" in result.stdout


def test_a_copy_without_its_source_exits_2_naming_it(h: Harness) -> None:
    h.target(["src.py"])
    h.open_pr(8, [Copied(None, "dst.py")])
    result = h.run()
    assert result.returncode == 2
    assert "dst.py" in result.stderr


def test_a_rename_without_its_old_path_exits_2_naming_it(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, [RenamedWithoutSource("new.py")])
    result = h.run()
    assert result.returncode == 2
    assert "new.py" in result.stderr


def test_an_unknown_rest_status_on_another_pr_exits_2_naming_it(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, [("a.py", "b.py"), OtherKind("lib.py", "teleported", "MODIFIED")])
    result = h.run()
    assert result.returncode == 2
    assert "teleported" in result.stderr


def test_a_file_with_no_change_kind_exits_2_not_1(h: Harness) -> None:
    h.target(["app.py"])
    h.open_pr(8, [NoChangeType("lib.py")])
    result = h.run()
    assert result.returncode == 2, result.stdout
    assert "lib.py" in result.stderr


def test_a_shared_number_is_named_beside_a_delete(h: Harness) -> None:
    h.target([Added("adrs/043_a.md")])
    h.open_pr(8, [Added("adrs/043_b.md"), Deleted("adrs/001_old.md")])
    result = h.run()
    assert result.returncode == 1, result.stderr
    assert "(both add number 043)" in result.stdout


def test_the_summary_counts_a_renamed_file_once(h: Harness) -> None:
    h.target([("old.py", "new.py"), "app.py"])
    result = h.run()
    assert f"PR #{TARGET} (base trunk) changes 2 files." in result.stdout, result.stderr


def test_the_summary_says_file_for_one_file(h: Harness) -> None:
    h.target(["app.py"])
    result = h.run()
    assert f"PR #{TARGET} (base trunk) changes 1 file." in result.stdout, result.stderr
