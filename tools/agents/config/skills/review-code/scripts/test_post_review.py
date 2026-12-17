"""Black-box tests for post_review.py.

The script runs as a subprocess, never imported, so it stays a single file. A fake `gh` on PATH
records every call, so no test can reach GitHub.

Run with: uv run --locked pytest tools/agents/config/skills/review-code/scripts/test_post_review.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).with_name("post_review.py")
REPO = "octo/widgets"
PATH_ = "deploy/app.yaml"

# A body a shell would rewrite: backticks, $(...), double quotes, a fenced block, newlines, colons.
TRICKY_BODY = (
    "Any objection to also setting `X-Forwarded-Uri` here?\n\n"
    "```nginx\nproxy_set_header X-Forwarded-Uri $request_uri;\n```\n\n"
    'The old "remember to `rollout restart`" note: see $(whoami) and `a:b:c`.'
)

FAKE_GH = """#!/bin/sh
printf '%s\\n' "$*" >> "$GH_CALLS"
if [ "$1" = pr ] && [ "$2" = view ]; then
  if [ -n "$GH_VIEW_FAIL" ]; then echo "gh: Not Found (HTTP 404)" >&2; exit 1; fi
  printf '%s\\n' "$GH_PR_VIEW"; exit 0
fi
if [ "$1" = repo ] && [ "$2" = view ]; then printf '%s\\n' "$GH_PERMISSION"; exit 0; fi
cat > "$GH_STDIN"
if [ -n "$GH_FAIL" ]; then echo "$GH_FAIL" >&2; exit 1; fi
echo '{"html_url": "https://github.com/octo/widgets/pull/7#pullrequestreview-1"}'
"""

# What the script's `gh pr view --jq` reduces a PR to: whether a bot opened it, its files, and
# whether it is still open. The fake `gh` returns these as they are, so the `--jq` expression itself
# is exercised only by a dry run against a real PR.
OPEN: dict[str, Any] = {"state": "OPEN", "mergedAt": None, "closedAt": None, "mergedBy": None}
MERGED: dict[str, Any] = {
    "state": "MERGED",
    "mergedAt": "2026-12-14T16:55:19Z",
    "closedAt": "2026-12-14T16:55:19Z",
    "mergedBy": "octocat",
}
CLOSED: dict[str, Any] = {
    "state": "CLOSED",
    "mergedAt": None,
    "closedAt": "2026-12-14T17:13:10Z",
    "mergedBy": None,
}
HUMAN_PR: dict[str, Any] = {"bot": False, "files": ["src/app.py"], **OPEN}
BOT_BUMP: dict[str, Any] = {"bot": True, "files": ["Cargo.lock", "ui/tui/Cargo.toml"], **OPEN}
HUMAN_BUMP: dict[str, Any] = {"bot": False, "files": ["package.json", "package-lock.json"], **OPEN}


class Harness:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.calls = tmp_path / "gh_calls"
        self.stdin = tmp_path / "gh_stdin"
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "GH_CALLS": str(self.calls),
            "GH_STDIN": str(self.stdin),
            "GH_PR_VIEW": json.dumps(HUMAN_PR),
            "GH_PERMISSION": "ADMIN",
        }

    def pr_is(self, pr: dict[str, Any]) -> None:
        self.env["GH_PR_VIEW"] = json.dumps(pr)

    def write_review(self, review: Any) -> Path:
        path = self.tmp_path / "review.json"
        path.write_text(review if isinstance(review, str) else json.dumps(review))
        return path

    def run(self, *args: str, fail_gh: str | None = None) -> subprocess.CompletedProcess[str]:
        """`fail_gh` is the error the fake `gh` prints when posting the review fails."""
        env = {**self.env, **({"GH_FAIL": fail_gh} if fail_gh else {})}
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )

    def gh_was_called(self) -> bool:
        return self.calls.exists()

    def review_was_posted(self) -> bool:
        return self.calls.exists() and "/reviews" in self.calls.read_text()


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def comment(**overrides: Any) -> dict[str, Any]:
    return {
        "path": PATH_,
        "line": 12,
        "side": "RIGHT",
        "body": "Looks off.",
        **overrides,
    }


def review(**overrides: Any) -> dict[str, Any]:
    return {
        "event": "COMMENT",
        "body": "Summary.",
        "comments": [comment()],
        **overrides,
    }


def dry_run(h: Harness, rev: Any) -> dict[str, Any]:
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert not h.review_was_posted()
    return json.loads(result.stdout)


def test_comment_and_review_bodies_reach_the_payload_unchanged(h: Harness) -> None:
    payload = dry_run(h, review(body=TRICKY_BODY, comments=[comment(body=TRICKY_BODY)]))
    assert payload["body"] == TRICKY_BODY
    assert payload["comments"][0]["body"] == TRICKY_BODY


def test_comment_without_side_is_placed_on_the_new_side(h: Harness) -> None:
    bare = {k: v for k, v in comment().items() if k != "side"}
    payload = dry_run(h, review(comments=[bare]))
    assert payload["comments"][0]["side"] == "RIGHT"


def test_commit_id_is_passed_through_when_given(h: Harness) -> None:
    payload = dry_run(h, review(commit_id="abc123"))
    assert payload["commit_id"] == "abc123"


def test_commit_id_is_omitted_when_not_given(h: Harness) -> None:
    payload = dry_run(h, review())
    assert "commit_id" not in payload


def test_approve_may_have_an_empty_body_and_no_comments(h: Harness) -> None:
    payload = dry_run(h, {"event": "APPROVE", "body": ""})
    assert payload == {"event": "APPROVE", "body": "", "comments": []}


def test_posts_the_payload_to_the_named_repo_and_prints_the_review_url(
    h: Harness,
) -> None:
    rev = review(body=TRICKY_BODY)
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO, "--post")
    assert result.returncode == 0, result.stderr
    assert f"repos/{REPO}/pulls/7/reviews" in h.calls.read_text()
    assert json.loads(h.stdin.read_text())["body"] == TRICKY_BODY
    assert "pullrequestreview-1" in result.stdout


# gh's own wording for an HTTP error, as `gh api` prints it
REFUSED = "gh: Unprocessable Entity (HTTP 422)"


def test_a_refused_review_exits_non_zero_and_says_nothing_was_posted(h: Harness) -> None:
    result = h.run("7", str(h.write_review(review())), "--repo", REPO, "--post", fail_gh=REFUSED)
    assert result.returncode != 0
    assert "HTTP 422" in result.stderr
    assert "nothing was posted" in result.stderr


@pytest.mark.parametrize(
    "error",
    [
        "gh: Bad Gateway (HTTP 502)",
        'Post "https://api.github.com/repos/octo/widgets/pulls/7/reviews": EOF',
    ],
)
def test_a_failure_that_is_not_a_refusal_says_the_review_may_have_been_posted(
    h: Harness, error: str
) -> None:
    result = h.run("7", str(h.write_review(review())), "--repo", REPO, "--post", fail_gh=error)
    assert result.returncode != 0
    assert "may have been posted" in result.stderr
    assert f"gh pr view 7 -R {REPO} --json reviews" in result.stderr
    assert "nothing was posted" not in result.stderr
    assert error in result.stderr


def test_missing_repo_is_a_usage_error(h: Harness) -> None:
    result = h.run("7", str(h.write_review(review())), "--post")
    assert result.returncode != 0
    assert "--repo" in result.stderr
    assert not h.gh_was_called()


@pytest.mark.parametrize(
    ("rev", "expected_in_message"),
    [
        ("{not json", "not valid JSON"),
        (review(event="LGTM"), "event"),
        (review(event="REQUEST_CHANGES", body=""), "needs a non-empty body"),
        (
            review(comments=[{k: v for k, v in comment().items() if k != "line"}]),
            "comments[0].line",
        ),
        (review(comments=[comment(), comment(line=0)]), "comments[1].line"),
        (review(comments=[comment(line="12")]), "comments[0].line"),
        (review(comments=[comment(side="right")]), "comments[0].side"),
        (review(comments=[comment(path="")]), "comments[0].path"),
        (review(comments=[comment(body="")]), "comments[0].body"),
    ],
    ids=[
        "invalid-json",
        "unknown-event",
        "request-changes-without-body",
        "comment-missing-line",
        "comment-line-zero",
        "comment-line-string",
        "comment-side-lowercase",
        "comment-empty-path",
        "comment-empty-body",
    ],
)
def test_invalid_review_is_rejected_before_posting(
    h: Harness, rev: Any, expected_in_message: str
) -> None:
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO, "--post")
    assert result.returncode != 0
    assert expected_in_message in result.stderr
    assert "Traceback" not in result.stderr
    assert not h.gh_was_called()


# The point and its reasoning run together in one paragraph. Short enough to read in one pass as a
# comment, but a review body this shape still hides its point.
UNBROKEN = "Can you add a bootstrap test for this line? Every frontend test mocks `useAuth`."
BROKEN = "Can you add a bootstrap test for this line?\n\nEvery frontend test mocks `useAuth`."


SENTENCES_NOTE = "runs several sentences together"
LENGTH_NOTE = "words, over the"


def words(n: int) -> str:
    """A body of exactly n words in one sentence, so only its length can draw a note."""
    return " ".join(["word"] * n)


# Over the comment limit, so splitting off the point still helps a skimming reader.
LONG_UNBROKEN = f"Can you add a bootstrap test for this line? {words(60)}."


def test_dry_run_notes_a_long_comment_written_as_one_multi_sentence_paragraph(h: Harness) -> None:
    rev = review(comments=[comment(body=BROKEN), comment(body=LONG_UNBROKEN, line=81)])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert f"comments[1] {PATH_}:81 {SENTENCES_NOTE}" in result.stderr
    assert "comments[0]" not in result.stderr
    assert json.loads(result.stdout)["comments"][1]["body"] == LONG_UNBROKEN


def test_dry_run_lets_a_short_comment_keep_two_sentences_in_one_paragraph(h: Harness) -> None:
    # Splitting a two-sentence comment only adds lines for the author to read.
    rev = review(comments=[comment(body=UNBROKEN)])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert SENTENCES_NOTE not in result.stderr


@pytest.mark.parametrize(("n", "noted"), [(100, False), (101, True)])
def test_dry_run_notes_a_review_body_over_100_words(h: Harness, n: int, noted: bool) -> None:
    result = h.run("7", str(h.write_review(review(body=words(n)))), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert (f"body runs to {n} {LENGTH_NOTE}" in result.stderr) is noted


def test_dry_run_lets_a_bot_prs_body_run_long(h: Harness) -> None:
    # A bot's PR takes no inline comments, so its body carries every finding's evidence.
    h.pr_is(BOT_BUMP)
    rev = review(body=words(200), comments=[])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "body runs to" not in result.stderr


@pytest.mark.parametrize(("n", "noted"), [(60, False), (61, True)])
def test_dry_run_notes_a_comment_over_60_words(h: Harness, n: int, noted: bool) -> None:
    rev = review(comments=[comment(body=words(n), line=81)])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert (f"comments[0] {PATH_}:81 runs to {n} {LENGTH_NOTE}" in result.stderr) is noted


def test_dry_run_leaves_a_code_example_out_of_a_comments_length(h: Harness) -> None:
    # A suggested fix is read at a glance, so it should not push a comment over its limit.
    code = "\n".join(f"line_{i} = {i}  # {words(5)}" for i in range(10))
    body = f"{words(40)}\n\n```python\n{code}\n```"
    rev = review(comments=[comment(body=body, line=81)])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "runs to" not in result.stderr


def test_dry_run_leaves_a_bulleted_check_list_out_of_the_body_length(h: Harness) -> None:
    # A dependency update's approval lists one bullet per check, which the reader scans, not reads.
    checks = "\n".join(f"{marker} {words(10)}" for marker in ("-", "*", "+", "1.", "2."))
    body = f"{words(50)}\n\n{checks}"
    result = h.run("7", str(h.write_review(review(body=body))), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "body runs to" not in result.stderr


def test_dry_run_notes_a_review_body_written_as_one_multi_sentence_paragraph(h: Harness) -> None:
    result = h.run("7", str(h.write_review(review(body=UNBROKEN))), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "body" in result.stderr


@pytest.mark.parametrize(
    "body",
    [
        BROKEN,
        # How GitHub's web editor saved the same split on PR 257: a trailing space, then CRLF.
        BROKEN.replace("?\n\n", "? \r\n\r\n"),
        "Looks off, can you check the empty-queue case?",
    ],
    ids=["point-split-off", "point-split-off-crlf", "single-sentence"],
)
def test_dry_run_says_nothing_about_bodies_that_already_read_well(h: Harness, body: str) -> None:
    rev = review(body=body, comments=[comment(body=body)])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


APPROVAL_NOTE = "an approval leaves every finding to the author"


@pytest.mark.parametrize(
    "body",
    [
        # What PR 341's approval said before it was softened.
        "Two need fixing before you merge: the re-check and the flaky test.",
        "The flaky test must be fixed.",
        "This one is required.",
        "The re-check is a blocker.",
        "I'd strongly consider fixing the re-check.",
        "I recommend locking the row.",
        "Worth doing before merging.",
    ],
    ids=["need-fixing", "must", "required", "blocker", "preference", "recommend", "timing"],
)
def test_dry_run_notes_an_approval_body_that_asks_for_something(h: Harness, body: str) -> None:
    rev = review(event="APPROVE", body=body, comments=[])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "note: body " in result.stderr
    assert APPROVAL_NOTE in result.stderr
    assert json.loads(result.stdout)["body"] == body


def test_dry_run_notes_an_approval_comment_that_says_must(h: Harness) -> None:
    rev = review(event="APPROVE", body="", comments=[comment(body="This must be locked.", line=81)])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert f"comments[0] {PATH_}:81" in result.stderr
    assert APPROVAL_NOTE in result.stderr


@pytest.mark.parametrize(
    "rev",
    [
        # An inline comment may say what the reviewer would pick.
        review(event="APPROVE", body="", comments=[comment(body="I'd go with the lock here.")]),
        # An approval's approach question, and "non-blocking", ask for nothing.
        review(
            event="APPROVE",
            body=(
                "This can merge as it is.\n\n"
                "Could each session have its own lock file? You could delete the shared lock.\n\n"
                "**What the comments address:**\n"
                "- One non-blocking race (`src/cache.py:77`)"
            ),
            comments=[],
        ),
        # Outside an approval, asking for a fix is the point.
        review(event="REQUEST_CHANGES", body="The flaky test must be fixed.", comments=[]),
    ],
    ids=["preference-in-comment", "approach-question-and-summary", "request-changes"],
)
def test_dry_run_says_nothing_about_reviews_that_ask_only_where_they_may(
    h: Harness, rev: dict[str, Any]
) -> None:
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_posting_prints_no_note(h: Harness) -> None:
    rev = review(body=UNBROKEN, comments=[comment(body=UNBROKEN)])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO, "--post")
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_missing_review_file_is_rejected_before_posting(h: Harness) -> None:
    result = h.run("7", str(h.tmp_path / "nope.json"), "--repo", REPO, "--post")
    assert result.returncode != 0
    assert "nope.json" in result.stderr
    assert "Traceback" not in result.stderr
    assert not h.gh_was_called()


# A bot cannot read a review or push a fix, so findings on its PR are for the user to fix on the
# branch, and a change request would sit there with nobody to answer it.


@pytest.mark.parametrize(
    "rev",
    [
        review(event="REQUEST_CHANGES", comments=[]),
        review(event="COMMENT"),
        review(event="APPROVE"),
    ],
    ids=["request-changes", "inline-comment-on-comment", "inline-comment-on-approve"],
)
@pytest.mark.parametrize("dry", [True, False], ids=["dry-run", "post"])
def test_a_bot_authored_pr_refuses_a_change_request_or_inline_comments(
    h: Harness, rev: dict[str, Any], dry: bool
) -> None:
    h.pr_is(BOT_BUMP)
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO, *([] if dry else ["--post"]))
    assert result.returncode != 0
    assert "bot" in result.stderr
    assert "fix" in result.stderr
    assert not h.review_was_posted()


def test_a_bot_authored_pr_accepts_an_approval_without_inline_comments(h: Harness) -> None:
    h.pr_is(BOT_BUMP)
    rev = {"event": "APPROVE", "body": "Approving.\n\n- **Tests:** pass.", "comments": []}
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO, "--post")
    assert result.returncode == 0, result.stderr
    assert h.review_was_posted()


def test_a_pr_that_cannot_be_read_posts_nothing(h: Harness) -> None:
    h.env["GH_VIEW_FAIL"] = "1"
    result = h.run("7", str(h.write_review(review())), "--repo", REPO, "--post")
    assert result.returncode != 0
    assert "HTTP 404" in result.stderr
    assert not h.review_was_posted()


# An approval of a dependency update is only as good as the checks behind it, and nobody reading
# the PR can see them unless the body lists them.

UNLISTED = "Approving, everything checks out."
CHECKS = "**Why it's safe to merge:**\n- **Releases:** none yanked.\n- **Tests:** pass at abc123."
LISTED = f"Approving.\n\n{CHECKS}"
SUMMARY = "**What the findings address:**\n- The docs build pins the old urllib3 (`docs/req.txt:4`)"
EVIDENCE = "- **Old pin in the docs build.** `docs/req.txt:4` pins urllib3 1.26."
UNLABELLED = "Approving.\n\n- **Releases:** none yanked.\n- **Tests:** pass at abc123."


@pytest.mark.parametrize("pr", [BOT_BUMP, HUMAN_BUMP], ids=["bot", "human"])
def test_dry_run_notes_a_dependency_approval_that_lists_no_checks(
    h: Harness, pr: dict[str, Any]
) -> None:
    h.pr_is(pr)
    rev = {"event": "APPROVE", "body": UNLISTED, "comments": []}
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "dependency" in result.stderr
    assert "Why it's safe to merge" in result.stderr


@pytest.mark.parametrize(
    ("pr", "body"),
    [
        (BOT_BUMP, f"Approving.\n\n{SUMMARY}"),
        (HUMAN_BUMP, f"Approving.\n\n{SUMMARY}"),
        (BOT_BUMP, f"Approving.\n\n{SUMMARY}\n\n{EVIDENCE}"),
        (HUMAN_BUMP, UNLABELLED),
    ],
    ids=["summary-only-bot", "summary-only-human", "summary-and-evidence-bot", "unlabelled"],
)
def test_dry_run_notes_a_dependency_approval_whose_bullets_are_not_its_checks(
    h: Harness, pr: dict[str, Any], body: str
) -> None:
    # Only a list under the checks label shows what the approval rests on.
    h.pr_is(pr)
    rev = {"event": "APPROVE", "body": body, "comments": []}
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "lists no checks" in result.stderr


@pytest.mark.parametrize(
    ("pr", "event", "body"),
    [
        (BOT_BUMP, "APPROVE", LISTED),
        (BOT_BUMP, "APPROVE", f"Approving.\n\n{SUMMARY}\n\n{EVIDENCE}\n\n{CHECKS}"),
        (HUMAN_PR, "APPROVE", UNLISTED),
        (HUMAN_BUMP, "COMMENT", UNLISTED),
    ],
    ids=["listed", "listed-beside-findings", "not-a-dependency-change", "not-an-approval"],
)
def test_dry_run_says_nothing_when_no_check_list_is_owed(
    h: Harness, pr: dict[str, Any], event: str, body: str
) -> None:
    h.pr_is(pr)
    rev = {"event": event, "body": body, "comments": []}
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert "dependency" not in result.stderr


def test_a_bot_authored_pr_accepts_a_comment_without_inline_comments(h: Harness) -> None:
    h.pr_is(BOT_BUMP)
    rev = {"event": "COMMENT", "body": "The unused import still fails CI.", "comments": []}
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO, "--post")
    assert result.returncode == 0, result.stderr
    assert h.review_was_posted()


def test_a_refusal_on_a_bot_pr_allows_for_a_finding_left_unfixed(h: Harness) -> None:
    h.pr_is(BOT_BUMP)
    rev = review(event="REQUEST_CHANGES", comments=[])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode != 0
    assert "branch" in result.stderr
    assert "body" in result.stderr
    assert "then approve" not in result.stderr


@pytest.mark.parametrize("permission", ["READ", "TRIAGE", ""])
def test_a_refusal_on_a_bot_pr_the_user_cannot_push_to_says_to_comment(
    h: Harness, permission: str
) -> None:
    h.pr_is(BOT_BUMP)
    h.env["GH_PERMISSION"] = permission
    rev = review(event="REQUEST_CHANGES", comments=[])
    result = h.run("7", str(h.write_review(rev)), "--repo", REPO)
    assert result.returncode != 0
    assert "cannot push" in result.stderr
    assert "body" in result.stderr
    assert "PR's branch" not in result.stderr
    assert not h.review_was_posted()


# A review of a PR that has merged or closed reaches nobody who can act on it, so nothing is posted.


@pytest.mark.parametrize("dry", [True, False], ids=["dry-run", "post"])
def test_a_merged_pr_is_refused_with_who_merged_it_and_when(h: Harness, dry: bool) -> None:
    h.pr_is({**HUMAN_PR, **MERGED})
    result = h.run("7", str(h.write_review(review())), "--repo", REPO, *([] if dry else ["--post"]))
    assert result.returncode != 0
    assert "merged" in result.stderr
    assert "octocat" in result.stderr
    assert "2026-12-14 16:55 UTC" in result.stderr
    assert "Nothing was posted" in result.stderr
    assert not h.review_was_posted()


@pytest.mark.parametrize("dry", [True, False], ids=["dry-run", "post"])
def test_a_closed_pr_is_refused_with_when_it_closed(h: Harness, dry: bool) -> None:
    h.pr_is({**HUMAN_PR, **CLOSED})
    result = h.run("7", str(h.write_review(review())), "--repo", REPO, *([] if dry else ["--post"]))
    assert result.returncode != 0
    assert "closed" in result.stderr
    assert "2026-12-14 17:13 UTC" in result.stderr
    assert "Nothing was posted" in result.stderr
    assert not h.review_was_posted()


def test_a_pr_state_the_script_does_not_know_is_refused_and_named(h: Harness) -> None:
    h.pr_is({**HUMAN_PR, "state": "SOMETHING_NEW"})
    result = h.run("7", str(h.write_review(review())), "--repo", REPO, "--post")
    assert result.returncode != 0
    assert "SOMETHING_NEW" in result.stderr
    assert not h.review_was_posted()


def test_a_merged_pr_a_bot_opened_is_refused_for_being_merged(h: Harness) -> None:
    h.pr_is({**BOT_BUMP, **MERGED})
    result = h.run(
        "7", str(h.write_review(review(event="REQUEST_CHANGES"))), "--repo", REPO, "--post"
    )
    assert result.returncode != 0
    assert "merged" in result.stderr
    assert "bot" not in result.stderr
    assert not h.review_was_posted()


@pytest.mark.parametrize(
    ("pr", "field"),
    [
        ({**MERGED, "mergedBy": None}, "mergedBy"),
        ({**MERGED, "mergedAt": None}, "mergedAt"),
        ({**CLOSED, "closedAt": None}, "closedAt"),
        ({**MERGED, "mergedAt": "yesterday"}, "mergedAt"),
    ],
    ids=["merged-without-merger", "merged-without-time", "closed-without-time", "unreadable-time"],
)
def test_a_not_open_pr_missing_what_its_refusal_needs_is_refused_naming_the_field(
    h: Harness, pr: dict[str, Any], field: str
) -> None:
    h.pr_is({**HUMAN_PR, **pr})
    result = h.run("7", str(h.write_review(review())), "--repo", REPO, "--post")
    assert result.returncode != 0
    assert field in result.stderr
    assert not h.review_was_posted()


# A post is the one run hub's ask rule holds, so it is the one that names a mode. Everything else
# is a dry run.


def test_a_run_that_names_no_mode_prints_the_payload_and_posts_nothing(h: Harness) -> None:
    result = h.run("7", str(h.write_review(review())), "--repo", REPO)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["body"] == "Summary."
    assert not h.review_was_posted()


def test_a_post_sends_exactly_the_payload_the_dry_run_printed(h: Harness) -> None:
    path = str(h.write_review(review(body=TRICKY_BODY, comments=[comment(body=TRICKY_BODY)])))
    printed = json.loads(h.run("7", path, "--repo", REPO).stdout)
    result = h.run("7", path, "--repo", REPO, "--post")
    assert result.returncode == 0, result.stderr
    assert json.loads(h.stdin.read_text()) == printed


@pytest.mark.parametrize("flag", ["--pos", "--dry-run"])
def test_an_abbreviated_or_retired_mode_flag_is_a_usage_error(h: Harness, flag: str) -> None:
    result = h.run("7", str(h.write_review(review())), "--repo", REPO, flag)
    assert result.returncode == 2
    assert flag in result.stderr
    assert not h.gh_was_called()
