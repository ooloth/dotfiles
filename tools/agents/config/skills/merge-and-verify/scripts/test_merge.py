"""Tests for merge.py, the gate merge-and-verify merges through.

Pure judging is tested in-process, loaded from the script's path so it stays a single file. The
command line is tested as a subprocess with a fake `gh` on PATH that answers from files and records
every call, so no test reaches GitHub.

Run with: uv run --locked pytest tools/agents/config/skills/merge-and-verify/scripts/test_merge.py
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

SCRIPT = Path(__file__).with_name("merge.py")
REPO = "octo/widgets"
PR = "305"
HEAD = "a332bdad17df579716f3d0aaf32a935d86d3acd7"
OLD = "0123456789abcdef0123456789abcdef01234567"
MERGED = "1e0d2d079ed3b07aef234cf0f5a4615c1a0d7181"
# The account the fake `gh api user` answers as unless a test says otherwise. It owns neither REPO
# nor the default PR, so the default PR still needs an approval.
VIEWER = "merge-agent"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("merge", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolve their annotations through sys.modules, so register before running
    sys.modules["merge"] = module
    spec.loader.exec_module(module)
    return module


mg = _load_script()


def check_run(name: str, conclusion: str = "SUCCESS", status: str = "COMPLETED") -> dict[str, Any]:
    return {"__typename": "CheckRun", "name": name, "status": status, "conclusion": conclusion}


def status_context(context: str, state: str = "SUCCESS") -> dict[str, Any]:
    return {"__typename": "StatusContext", "context": context, "state": state}


def review(state: str = "APPROVED", commit: str = HEAD, login: str = "ooloth") -> dict[str, Any]:
    return {
        "author": {"login": login},
        "state": state,
        "commit": {"oid": commit},
        "submittedAt": "2026-10-28T18:29:25Z",
    }


def files(*paths: str, renamed: bool = False) -> list[dict[str, Any]]:
    """Changed files shaped like the `files` field `gh pr view` and `gh pr list` answer with.

    With `renamed`, the first file is a rename, which GitHub shows by its new path alone.
    """
    return [
        {
            "path": path,
            "additions": 1,
            "deletions": 0,
            "changeType": "RENAMED" if renamed and i == 0 else "MODIFIED",
        }
        for i, path in enumerate(paths)
    ]


DEPLOY_FILES = files("deploy/prod/values.yaml", "deploy/dev/values.yaml", "deploy/README.md")


def pull_request(**overrides: Any) -> dict[str, Any]:
    """A PR shaped like `gh pr view --json` answered for example-app#305."""
    return {
        "state": "OPEN",
        "isDraft": False,
        "author": {"login": "ooloth"},
        "headRefOid": HEAD,
        "mergeStateStatus": "CLEAN",
        "changedFiles": 3,
        "files": DEPLOY_FILES,
        "reviews": [review()],
        "statusCheckRollup": [
            check_run("Analyze (javascript-typescript)"),
            status_context("example-project/example-api"),
        ],
        **overrides,
    }


SQUASH_ONLY = {"squashMergeAllowed": True, "mergeCommitAllowed": False, "rebaseMergeAllowed": False}


def merged_pr(
    number: int, *paths: str, checks: bool = False, unlisted: int = 0, renamed: bool = False
) -> dict[str, Any]:
    """One merged PR shaped like `gh pr list --json number,changedFiles,files,statusCheckRollup`.

    `unlisted` files are changed but left out of `files`, as GitHub leaves out files past its limit.
    """
    return {
        "number": number,
        "changedFiles": len(paths) + unlisted,
        "files": files(*paths, renamed=renamed),
        "statusCheckRollup": [check_run("ci")] if checks else [],
    }


def merged_history(*check_counts: int) -> list[dict[str, Any]]:
    """Recent merged PRs, newest first, each changing only `deploy/`, with this many checks each."""
    return [
        {
            "number": 300 - i,
            "changedFiles": 1,
            "files": files("deploy/values.yaml"),
            "statusCheckRollup": [check_run(f"ci-{j}") for j in range(n)],
        }
        for i, n in enumerate(check_counts)
    ]


# A repo whose merged PRs ran CI, so a head with no checks is a head CI skipped.
RUNS_CI = merged_history(2, 2, 0, 2)
# A repo none of whose recent merged PRs ran any check: a repo with no CI at all.
RUNS_NO_CI = merged_history(0, 0, 0, 0, 0)

FAKE_GH = """#!/bin/sh
printf '%s\\n' "$*" >> "$GH_CALLS"
case "$*" in
  "pr merge"*)
    if [ -n "$GH_MERGE_FAIL" ]; then echo "$GH_MERGE_FAIL" >&2; exit 1; fi ;;
  "pr view"*"--json mergeCommit"*) cat "$GH_MERGED" ;;
  "pr view"*) if [ -n "$GH_READ_FAIL" ]; then echo "HTTP 502" >&2; exit 1; fi; cat "$GH_PR" ;;
  "repo view"*) cat "$GH_REPO" ;;
  "api user"*) if [ -n "$GH_USER_FAIL" ]; then echo "HTTP 401" >&2; exit 1; fi; echo "$GH_VIEWER" ;;
  "pr list"*) if [ -n "$GH_HISTORY_FAIL" ]; then echo "HTTP 502" >&2; exit 1; fi; cat "$GH_HISTORY" ;;
  *) echo "unexpected gh call: $*" >&2; exit 9 ;;
esac
"""


class Harness:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.calls = tmp_path / "gh_calls"
        self.pr = tmp_path / "pr.json"
        self.repo = tmp_path / "repo.json"
        self.history = tmp_path / "history.json"
        merged = tmp_path / "merged.json"
        merged.write_text(json.dumps({"mergeCommit": {"oid": MERGED}}))
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "GH_CALLS": str(self.calls),
            "GH_PR": str(self.pr),
            "GH_REPO": str(self.repo),
            "GH_HISTORY": str(self.history),
            "GH_MERGED": str(merged),
            "GH_VIEWER": VIEWER,
        }

    def run(
        self,
        pr: dict[str, Any],
        *extra: str,
        repo: dict[str, Any] = SQUASH_ONLY,
        history: list[dict[str, Any]] = RUNS_CI,
        head: str = HEAD,
        env: dict[str, str] | None = None,
        repo_slug: str = REPO,
    ) -> subprocess.CompletedProcess[str]:
        self.pr.write_text(json.dumps(pr))
        self.repo.write_text(json.dumps(repo))
        self.history.write_text(json.dumps(history))
        return subprocess.run(
            [sys.executable, str(SCRIPT), PR, "--repo", repo_slug, "--head", head, *extra],
            check=False,
            capture_output=True,
            text=True,
            env={**self.env, **(env or {})},
        )

    def history_calls(self) -> list[str]:
        if not self.calls.exists():
            return []
        return [c for c in self.calls.read_text().splitlines() if c.startswith("pr list")]

    def merge_calls(self) -> list[str]:
        if not self.calls.exists():
            return []
        return [c for c in self.calls.read_text().splitlines() if c.startswith("pr merge")]


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def test_a_ready_pr_is_merged_once_with_the_allowed_method_and_the_checked_head(h: Harness) -> None:
    result = h.run(pull_request())

    assert result.returncode == 0, result.stderr
    assert h.merge_calls() == [f"pr merge {PR} -R {REPO} --squash --match-head-commit {HEAD}"]
    assert MERGED in result.stdout


def test_an_approval_on_an_older_head_still_counts(h: Harness) -> None:
    # A push to an approved PR never undoes its approval, whatever the push changes.
    result = h.run(pull_request(reviews=[review(commit=OLD)]))

    assert result.returncode == 0, result.stdout + result.stderr
    assert h.merge_calls() == [f"pr merge {PR} -R {REPO} --squash --match-head-commit {HEAD}"]


@pytest.mark.parametrize(
    "reviews",
    [[], [review(state="COMMENTED")], [review(), review(state="DISMISSED")]],
    ids=["no-reviews", "only-comments", "approval-dismissed"],
)
def test_a_pr_nobody_has_approved_is_refused(h: Harness, reviews: list[dict[str, Any]]) -> None:
    result = h.run(pull_request(reviews=reviews))

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "nobody has approved" in result.stdout


@pytest.mark.parametrize("owner", ["ooloth", "Ooloth"], ids=["same-case", "other-case"])
def test_the_owners_own_pr_merged_by_the_owner_needs_no_approval(h: Harness, owner: str) -> None:
    result = h.run(pull_request(reviews=[]), repo_slug=f"{owner}/hub", env={"GH_VIEWER": "ooloth"})

    assert result.returncode == 0, result.stdout + result.stderr
    assert h.merge_calls() == [f"pr merge {PR} -R {owner}/hub --squash --match-head-commit {HEAD}"]
    assert f"No approval needed: ooloth owns {owner}/hub and opened #{PR}" in result.stdout


@pytest.mark.parametrize(
    ("author", "repo_slug", "viewer"),
    [
        ("someone-else", "ooloth/hub", "ooloth"),
        ("ooloth", "an-org/hub", "ooloth"),
        ("ooloth", "ooloth/hub", "another-account"),
    ],
    ids=["someone-elses-pr", "owners-pr-on-an-org-repo", "merged-by-another-account"],
)
def test_any_other_unapproved_pr_is_still_refused(
    h: Harness, author: str, repo_slug: str, viewer: str
) -> None:
    pr = pull_request(reviews=[], author={"login": author})

    result = h.run(pr, repo_slug=repo_slug, env={"GH_VIEWER": viewer})

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "nobody has approved" in result.stdout


def test_a_failed_read_of_who_is_merging_exits_2_and_merges_nothing(h: Harness) -> None:
    result = h.run(pull_request(), env={"GH_USER_FAIL": "1"})

    assert result.returncode == 2
    assert h.merge_calls() == []


def test_a_head_that_moved_since_the_check_is_refused_naming_both_commits(h: Harness) -> None:
    result = h.run(pull_request(), head=OLD)

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert OLD in result.stdout
    assert HEAD in result.stdout


@pytest.mark.parametrize(
    ("checks", "named"),
    [
        ([check_run("tests", conclusion="FAILURE")], "tests"),
        ([status_context("deploy", state="ERROR")], "deploy"),
        ([], "no checks"),
    ],
)
def test_a_failed_or_missing_check_is_refused(
    h: Harness, checks: list[dict[str, Any]], named: str
) -> None:
    result = h.run(pull_request(statusCheckRollup=checks))

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert named in result.stdout


def test_a_head_with_no_checks_merges_when_the_repos_recent_merged_prs_ran_none(
    h: Harness,
) -> None:
    result = h.run(pull_request(statusCheckRollup=[]), history=RUNS_NO_CI)

    assert result.returncode == 0, result.stdout + result.stderr
    assert h.merge_calls() == [f"pr merge {PR} -R {REPO} --squash --match-head-commit {HEAD}"]
    assert "none of the repo's last 5 merged PRs ran a check" in result.stdout


def test_a_head_with_no_checks_is_refused_when_recent_merged_prs_ran_checks(h: Harness) -> None:
    result = h.run(pull_request(statusCheckRollup=[]), history=RUNS_CI)

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "3 of the repo's last 4 merged PRs ran checks" in result.stdout


def test_a_head_with_no_checks_is_refused_when_the_repo_has_no_merged_pr_to_compare(
    h: Harness,
) -> None:
    result = h.run(pull_request(statusCheckRollup=[]), history=[])

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "no merged PR" in result.stdout


def test_a_failed_read_of_merged_prs_exits_2_and_merges_nothing(h: Harness) -> None:
    result = h.run(
        pull_request(statusCheckRollup=[]), history=RUNS_NO_CI, env={"GH_HISTORY_FAIL": "1"}
    )

    assert result.returncode == 2
    assert h.merge_calls() == []


def test_a_head_with_no_checks_reads_the_fifty_most_recent_merged_prs_with_their_files(
    h: Harness,
) -> None:
    # Fifty, so a busy repo still shows three PRs that changed only each folder; their files say
    # which folders each one changed.
    h.run(pull_request(statusCheckRollup=[]), history=RUNS_NO_CI)

    assert len(h.history_calls()) == 1
    assert "--state merged --limit 50 " in h.history_calls()[0]
    assert "--json number,changedFiles,files,statusCheckRollup" in h.history_calls()[0]


NEW_FOLDER_FILES = files("brand-new/a.txt", "brand-new/b.txt", "brand-new/c.txt")


def test_a_check_on_the_sixth_most_recent_merged_pr_does_not_stop_the_repo_wide_pass(
    h: Harness,
) -> None:
    # The repo-wide rule looks only at the last five, so a repo that drops its CI can merge through
    # the gate again after five merges by hand. The head changes a folder no merged PR changed, so
    # only the repo-wide rule can let it through.
    history = [merged_pr(300 - i, "docs/notes.md") for i in range(5)]
    history.append(merged_pr(295, "docs/notes.md", checks=True))

    result = h.run(pull_request(statusCheckRollup=[], files=NEW_FOLDER_FILES), history=history)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "none of the repo's last 5 merged PRs ran a check" in result.stdout


def test_a_head_with_no_checks_merges_on_the_repo_wide_rule_whatever_its_folders_history(
    h: Harness,
) -> None:
    # No merged PR ever changed only `brand-new/`, so the folder rule could not pass it.
    result = h.run(pull_request(statusCheckRollup=[], files=NEW_FOLDER_FILES), history=RUNS_NO_CI)

    assert result.returncode == 0, result.stdout + result.stderr
    assert h.merge_calls() == [f"pr merge {PR} -R {REPO} --squash --match-head-commit {HEAD}"]
    assert "none of the repo's last 5 merged PRs ran a check" in result.stdout


def deploy_history(
    checked: tuple[int, ...] = (), deploy_only: tuple[int, ...] = (129, 127, 126, 125)
) -> list[dict[str, Any]]:
    """Merged PRs, newest first: checked `infrastructure/` PRs and the given `deploy/`-only PRs.

    The `infrastructure/` PRs that ran checks sit among the last five, so the repo-wide rule never
    passes and only the folder rule can.
    """
    numbers = sorted({130, 128, *deploy_only}, reverse=True)
    return [
        merged_pr(n, "deploy/values.yaml", checks=n in checked)
        if n in deploy_only
        else merged_pr(n, "infrastructure/main.tf", checks=True)
        for n in numbers
    ]


def test_a_head_with_no_checks_merges_when_its_folders_last_three_single_folder_prs_ran_none(
    h: Harness,
) -> None:
    # #125 ran checks, but it is the fourth most recent `deploy/`-only PR, so it is not counted.
    result = h.run(pull_request(statusCheckRollup=[]), history=deploy_history(checked=(125,)))

    assert result.returncode == 0, result.stdout + result.stderr
    assert h.merge_calls() == [f"pr merge {PR} -R {REPO} --squash --match-head-commit {HEAD}"]
    assert "deploy (#129, #127, #126)" in result.stdout


def test_a_head_with_no_checks_is_refused_when_one_of_its_folders_last_three_prs_ran_checks(
    h: Harness,
) -> None:
    result = h.run(pull_request(statusCheckRollup=[]), history=deploy_history(checked=(127,)))

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "#127" in result.stdout


def test_a_head_with_no_checks_is_refused_when_its_folder_has_fewer_than_three_single_folder_prs(
    h: Harness,
) -> None:
    result = h.run(
        pull_request(statusCheckRollup=[]), history=deploy_history(deploy_only=(129, 127))
    )

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "found 2" in result.stdout


def test_a_thin_folder_history_names_how_many_merged_prs_github_returned(h: Harness) -> None:
    # GitHub returned 6 merged PRs, fewer than the 50 asked for, so the search covered only 6.
    history = deploy_history()

    result = h.run(pull_request(statusCheckRollup=[], files=NEW_FOLDER_FILES), history=history)

    assert len(history) == 6
    assert "among the repo's last 6 merged PRs" in result.stdout


@pytest.mark.parametrize(
    "unknown",
    [{"unlisted": 1}, {"renamed": True}],
    ids=["files-not-all-listed", "renamed-a-file"],
)
def test_a_merged_pr_whose_folders_are_not_all_known_does_not_count_as_a_single_folder_pr(
    h: Harness, unknown: dict[str, Any]
) -> None:
    # #126's listed files are all in `deploy/`, but a file GitHub didn't list, or the folder a
    # renamed file left, may be elsewhere. Without it, `deploy/` has only two single-folder PRs.
    history = [
        merged_pr(130, "infrastructure/main.tf", checks=True),
        merged_pr(129, "deploy/values.yaml"),
        merged_pr(127, "deploy/values.yaml"),
        merged_pr(126, "deploy/values.yaml", **unknown),
    ]

    result = h.run(pull_request(statusCheckRollup=[]), history=history)

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "found 2" in result.stdout


@pytest.mark.parametrize(
    ("build_checked", "exit_code"),
    [(False, 0), (True, 1)],
    ids=["both-folders-unchecked", "one-folder-checked"],
)
def test_a_head_changing_two_folders_merges_only_when_both_folders_went_unchecked(
    h: Harness, build_checked: bool, exit_code: int
) -> None:
    history = deploy_history()
    history.extend(
        merged_pr(n, "build/pipeline.yaml", checks=build_checked and n == 120)
        for n in (122, 121, 120)
    )
    pr = pull_request(
        statusCheckRollup=[],
        files=files("deploy/values.yaml", "build/pipeline.yaml"),
        changedFiles=2,
    )

    result = h.run(pr, history=history)

    assert result.returncode == exit_code, result.stdout + result.stderr
    assert len(h.merge_calls()) == 1 - exit_code


def readme_history() -> list[dict[str, Any]]:
    """Unchecked merged PRs that changed only root files, after a checked `infrastructure/` PR."""
    return [
        merged_pr(130, "infrastructure/main.tf", checks=True),
        merged_pr(129, "README.md"),
        merged_pr(128, "README.md", "LICENSE"),
        merged_pr(127, "README.md"),
    ]


def test_files_at_the_root_form_a_folder_of_their_own(h: Harness) -> None:
    # The head changes a root file none of those PRs changed, so it passes only if every file at
    # the root shares one folder.
    pr = pull_request(statusCheckRollup=[], files=files("CONTRIBUTING.md"), changedFiles=1)

    result = h.run(pr, history=readme_history())

    assert result.returncode == 0, result.stdout + result.stderr
    assert "(#129, #128, #127)" in result.stdout


def test_prs_that_changed_only_root_files_do_not_vouch_for_a_folder(h: Harness) -> None:
    result = h.run(pull_request(statusCheckRollup=[]), history=readme_history())

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "found 0" in result.stdout


def test_a_head_with_no_checks_whose_files_github_did_not_all_list_is_refused(h: Harness) -> None:
    # A file that isn't listed can't be sorted into a folder, so the folder rule can't judge the
    # PR, even though every folder that is listed went unchecked.
    result = h.run(pull_request(statusCheckRollup=[], changedFiles=4), history=deploy_history())

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "lists 3 of the 4 files" in result.stdout


def test_a_folder_that_ran_checks_is_the_refusal_even_when_github_did_not_list_every_file(
    h: Harness,
) -> None:
    # #127 ran checks on `deploy/`, so the head is refused whatever the unlisted file is, and that
    # is the reason a person can act on.
    pr = pull_request(statusCheckRollup=[], changedFiles=4)

    result = h.run(pr, history=deploy_history(checked=(127,)))

    assert result.returncode == 1
    assert "#127" in result.stdout
    assert "lists 3 of the 4 files" not in result.stdout


def test_a_head_with_no_checks_that_renames_a_file_is_refused(h: Harness) -> None:
    # GitHub shows a renamed file by its new path alone, so the folder it left can't be judged.
    pr = pull_request(
        statusCheckRollup=[], files=files(*(f["path"] for f in DEPLOY_FILES), renamed=True)
    )

    result = h.run(pr, history=deploy_history())

    assert result.returncode == 1
    assert h.merge_calls() == []
    assert "renames 1 file" in result.stdout


def test_the_refusal_for_unknown_folders_never_points_around_the_gate(h: Harness) -> None:
    # Agents merge only through this gate, so the way forward is CI on the head or a smaller PR.
    pr = pull_request(
        statusCheckRollup=[],
        changedFiles=4,
        files=files(*(f["path"] for f in DEPLOY_FILES), renamed=True),
    )

    result = h.run(pr, history=deploy_history())

    assert "get CI to run on the head" in result.stdout
    assert "by hand" not in result.stdout


@pytest.mark.parametrize(
    "unknown",
    [
        {"changedFiles": 4},
        {"files": files("deploy/a.yaml", "deploy/b.yaml", "deploy/c.yaml", renamed=True)},
    ],
    ids=["files-not-all-listed", "renamed-a-file"],
)
def test_a_head_with_passing_checks_merges_whether_or_not_github_lists_every_file(
    h: Harness, unknown: dict[str, Any]
) -> None:
    # Only the folder rule reads the file list, so a head CI checked never needs it.
    result = h.run(pull_request(**unknown))

    assert result.returncode == 0, result.stdout + result.stderr
    assert h.merge_calls() == [f"pr merge {PR} -R {REPO} --squash --match-head-commit {HEAD}"]


def test_a_head_with_no_checks_in_a_repo_without_ci_merges_whether_or_not_github_lists_every_file(
    h: Harness,
) -> None:
    # The repo-wide rule passes it before the folder rule, the only reader of the file list, runs.
    result = h.run(pull_request(statusCheckRollup=[], changedFiles=4), history=RUNS_NO_CI)

    assert result.returncode == 0, result.stdout + result.stderr
    assert h.merge_calls() == [f"pr merge {PR} -R {REPO} --squash --match-head-commit {HEAD}"]


# A file in each folder the property draws from, the repo's root among them.
FILE_IN = {"deploy": "deploy/values.yaml", "build": "build/pipeline.yaml", "root": "README.md"}
# How GitHub can show a merged PR: every file listed, some left out, or a file renamed.
LISTINGS = ["complete", "complete", "not-all-listed", "renamed"]


def _history_entry() -> st.SearchStrategy[tuple[frozenset[str], bool, str]]:
    # Half the PRs change one folder and half their listings are complete, so each folder often has
    # three single-folder PRs whose folders are all known.
    single = st.sampled_from(sorted(FILE_IN)).map(lambda folder: frozenset({folder}))
    several = st.sets(st.sampled_from(sorted(FILE_IN)), min_size=2).map(frozenset)
    return st.tuples(st.one_of(single, several), st.booleans(), st.sampled_from(LISTINGS))


def _merged_pr_answer(number: int, folders: frozenset[str], ran: bool, listing: str) -> Any:
    return merged_pr(
        number,
        *sorted(FILE_IN[folder] for folder in folders),
        checks=ran,
        unlisted=1 if listing == "not-all-listed" else 0,
        renamed=listing == "renamed",
    )


@given(entries=st.lists(_history_entry(), max_size=50), folder=st.sampled_from(sorted(FILE_IN)))
def test_a_folder_went_unchecked_exactly_when_its_last_three_single_folder_prs_ran_no_checks(
    entries: list[tuple[frozenset[str], bool, str]], folder: str
) -> None:
    # Merged PRs whose folders aren't all known never count as having changed only one folder.
    history = mg.parse_ci_history(
        [_merged_pr_answer(1000 - i, *entry) for i, entry in enumerate(entries)]
    )
    single_folder_checks = [
        ran for folders, ran, listing in entries if folders == {folder} and listing == "complete"
    ]
    expected_unchecked = len(single_folder_checks) >= 3 and True not in single_folder_checks[:3]

    (verdict,) = mg.judge_folders(frozenset({mg.folder_of(FILE_IN[folder])}), history)

    assert isinstance(verdict, mg.UncheckedFolder) == expected_unchecked


def test_a_head_with_checks_never_reads_merged_prs(h: Harness) -> None:
    result = h.run(pull_request(), history=RUNS_NO_CI)

    assert result.returncode == 0, result.stderr
    assert h.history_calls() == []


def test_a_failing_check_is_refused_even_when_recent_merged_prs_ran_none(h: Harness) -> None:
    result = h.run(
        pull_request(statusCheckRollup=[check_run("tests", conclusion="FAILURE")]),
        history=RUNS_NO_CI,
    )

    assert result.returncode == 1
    assert h.merge_calls() == []


@pytest.mark.parametrize(
    "checks",
    [
        [check_run("tests", conclusion="", status="IN_PROGRESS")],
        [check_run("tests", conclusion="", status="QUEUED")],
        [status_context("deploy", state="PENDING")],
        [status_context("deploy", state="EXPECTED")],
    ],
    ids=["in-progress", "queued", "status-pending", "status-expected"],
)
@pytest.mark.parametrize("merge_state", ["CLEAN", "BLOCKED", "UNSTABLE"])
def test_a_check_still_running_is_a_wait_that_exits_3_and_merges_nothing(
    h: Harness, checks: list[dict[str, Any]], merge_state: str
) -> None:
    result = h.run(pull_request(statusCheckRollup=checks, mergeStateStatus=merge_state))

    assert result.returncode == 3, result.stdout + result.stderr
    assert h.merge_calls() == []
    assert "still running" in result.stdout


def test_a_running_check_beside_a_real_refusal_is_not_a_wait(h: Harness) -> None:
    pr = pull_request(
        statusCheckRollup=[
            check_run("tests", conclusion="", status="IN_PROGRESS"),
            check_run("lint", conclusion="FAILURE"),
        ]
    )

    result = h.run(pr)

    assert result.returncode == 1
    assert "lint" in result.stdout
    assert "tests" in result.stdout


def test_github_blocking_with_every_check_passed_is_not_a_wait(h: Harness) -> None:
    result = h.run(pull_request(mergeStateStatus="BLOCKED"))

    assert result.returncode == 1
    assert "BLOCKED" in result.stdout


def test_an_outstanding_change_request_is_refused(h: Harness) -> None:
    pr = pull_request(
        reviews=[review(), review(state="CHANGES_REQUESTED", login="second-reviewer")]
    )

    result = h.run(pr)

    assert result.returncode == 1
    assert "second-reviewer" in result.stdout


def test_a_pr_that_changes_no_files_is_refused_and_merges_nothing(h: Harness) -> None:
    # A branch whose head tree matches its base would squash-merge as an empty commit, and every
    # other condition can still hold: approvals, passing checks and GitHub's CLEAN all survive it.
    result = h.run(pull_request(changedFiles=0))

    assert result.returncode == 1
    assert "changes no files" in result.stdout
    assert h.merge_calls() == []


def test_the_ready_line_names_how_many_files_the_pr_changes(h: Harness) -> None:
    pr = pull_request(changedFiles=14, files=files(*(f"deploy/{n}.yaml" for n in range(14))))

    result = h.run(pr, "--check-only")

    assert result.returncode == 0, result.stderr
    assert "14 files" in result.stdout


def test_check_only_reports_readiness_and_never_merges(h: Harness) -> None:
    result = h.run(pull_request(), "--check-only")

    assert result.returncode == 0, result.stderr
    assert h.merge_calls() == []
    assert "ready" in result.stdout.lower()


def test_a_merge_github_refuses_is_reported_as_not_merged(h: Harness) -> None:
    result = h.run(pull_request(), env={"GH_MERGE_FAIL": "Head branch was modified"})

    assert result.returncode == 1
    assert "Head branch was modified" in result.stdout + result.stderr
    assert "not merged" in (result.stdout + result.stderr).lower()


def test_a_failed_read_exits_2_and_merges_nothing(h: Harness) -> None:
    result = h.run(pull_request(), env={"GH_READ_FAIL": "1"})

    assert result.returncode == 2
    assert h.merge_calls() == []


def test_a_head_that_is_not_a_full_sha_is_refused_before_any_call(h: Harness) -> None:
    result = h.run(pull_request(), head="a332bda")

    assert result.returncode == 2
    assert not h.calls.exists()


CONDITIONS = ["closed", "draft", "unapproved", "changes", "failing", "unmergeable", "empty"]


def broken_pull_request(broken: set[str], running: bool = False) -> dict[str, Any]:
    """A ready PR with each named condition broken, each one independently of the others."""
    reviews = [] if "unapproved" in broken else [review(commit=OLD)]
    if "changes" in broken:
        reviews.append(review(state="CHANGES_REQUESTED", login="second-reviewer"))
    checks = [check_run("tests", conclusion="FAILURE" if "failing" in broken else "SUCCESS")]
    if running:
        checks.append(check_run("deploy", conclusion="", status="IN_PROGRESS"))
    return pull_request(
        state="MERGED" if "closed" in broken else "OPEN",
        isDraft="draft" in broken,
        reviews=reviews,
        statusCheckRollup=checks,
        mergeStateStatus="DIRTY" if "unmergeable" in broken else "CLEAN",
        changedFiles=0 if "empty" in broken else 3,
        files=[] if "empty" in broken else DEPLOY_FILES,
    )


@given(
    broken=st.sets(st.sampled_from(CONDITIONS), min_size=1),
    moved=st.booleans(),
    running=st.booleans(),
)
def test_no_combination_of_failing_conditions_is_judged_ready_or_a_wait(
    broken: set[str], moved: bool, running: bool
) -> None:
    state = mg.parse_pull_request(broken_pull_request(broken, running), SQUASH_ONLY, REPO)

    verdict = mg.judge(state, mg.CommitSha(OLD if moved else HEAD), mg.GitHubLogin(VIEWER))

    assert isinstance(verdict, mg.NotReady)
    assert len(verdict.refusals) >= len(broken) + (1 if moved else 0)


@given(
    broken=st.sets(st.sampled_from([c for c in CONDITIONS if c != "unapproved"]), min_size=1),
    moved=st.booleans(),
    running=st.booleans(),
)
def test_the_owners_own_pr_is_still_refused_for_every_other_failing_condition(
    broken: set[str], moved: bool, running: bool
) -> None:
    pr = broken_pull_request(broken | {"unapproved"}, running)
    state = mg.parse_pull_request(pr, SQUASH_ONLY, mg.RepoSlug("ooloth/hub"))

    verdict = mg.judge(state, mg.CommitSha(OLD if moved else HEAD), mg.GitHubLogin("ooloth"))

    assert isinstance(verdict, mg.NotReady)
    assert not any(isinstance(r, mg.NoApproval) for r in verdict.refusals)
    assert len(verdict.refusals) >= len(broken) + (1 if moved else 0)


def test_every_condition_met_is_judged_ready_with_squash() -> None:
    state = mg.parse_pull_request(pull_request(), SQUASH_ONLY, REPO)

    verdict = mg.judge(state, mg.CommitSha(HEAD), mg.GitHubLogin(VIEWER))

    assert verdict == mg.Ready(method="squash")
