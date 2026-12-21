"""Black-box tests for review_depth.py.

The script runs as a subprocess, never imported, so it stays a single file. Each test builds a
git-format diff by hand and reads the recommendation back as JSON. The thresholds are guesses, so
the tests pin which side of each one a change falls on, read from the script's own constants
through its output, not the exact numbers.

Run with: uv run --locked pytest tools/agents/config/skills/review-code/scripts/test_review_depth.py
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

SCRIPT = Path(__file__).with_name("review_depth.py")


def file_diff(
    path: str,
    added: list[str] | None = None,
    removed: list[str] | None = None,
    *,
    status: str = "modified",
    old_path: str | None = None,
) -> str:
    added = added or []
    removed = removed or []
    old = old_path or path
    head = [f"diff --git a/{old} b/{path}"]
    if status == "added":
        head += ["new file mode 100644", "--- /dev/null", f"+++ b/{path}"]
    elif status == "deleted":
        head += ["deleted file mode 100644", f"--- a/{old}", "+++ /dev/null"]
    elif status == "renamed":
        head += [f"rename from {old}", f"rename to {path}", f"--- a/{old}", f"+++ b/{path}"]
    else:
        head += [f"--- a/{old}", f"+++ b/{path}"]
    if not added and not removed:
        return "\n".join(head) + "\n"
    hunk = [f"@@ -1,{len(removed) + 1} +1,{len(added) + 1} @@", " context"]
    hunk += [f"-{line}" for line in removed] + [f"+{line}" for line in added]
    return "\n".join(head + hunk) + "\n"


def run(diff: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        input=diff,
        capture_output=True,
        text=True,
        check=False,
    )


def recommend(diff: str) -> dict[str, Any]:
    result = run(diff, "--json")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def lines(n: int, prefix: str = "x = ") -> list[str]:
    return [f"{prefix}{i}" for i in range(n)]


class TestQuick:
    def test_docs_only(self) -> None:
        rec = recommend(file_diff("docs/guide.md", lines(200, "word ")))
        assert rec["depth"] == "quick"
        assert rec["docs_only"] is True

    def test_tests_only(self) -> None:
        rec = recommend(file_diff("pkg/tests/test_thing.py", lines(200)))
        assert rec["depth"] == "quick"
        assert rec["tests_only"] is True

    def test_small_code_change(self) -> None:
        rec = recommend(file_diff("pkg/thing.py", ["y = 2"], ["y = 1"]))
        assert rec["depth"] == "quick"


class TestStandard:
    def test_medium_code_change(self) -> None:
        rec = recommend(file_diff("pkg/thing.py", lines(60)) + file_diff("pkg/other.py", lines(5)))
        assert rec["depth"] == "standard"

    @pytest.mark.parametrize(
        "path", ["CLAUDE.md", "tools/x/config/AGENTS.md", "skills/review/SKILL.md"]
    )
    def test_agent_instructions_are_not_quick_even_as_docs(self, path: str) -> None:
        rec = recommend(file_diff(path, ["one more rule"]))
        assert rec["depth"] == "standard"
        assert rec["risky_paths"] == {"agent-instructions": [path]}


class TestDeep:
    @pytest.mark.parametrize(
        ("path", "risk"),
        [
            ("src/auth/views.py", "auth"),
            ("app/oauth_client.py", "auth"),
            ("app/permissions.py", "auth"),
            ("db/migrations/0042_add_index.py", "migrations"),
            ("sql/backfill.sql", "migrations"),
            (".github/workflows/check.yml", "ci"),
            ("infra/main.tf", "infra"),
            ("services/api/Dockerfile", "infra"),
            (".env.production", "secrets"),
            ("certs/server.pem", "secrets"),
        ],
    )
    def test_a_risky_path_makes_even_a_one_line_change_deep(self, path: str, risk: str) -> None:
        rec = recommend(file_diff(path, ["changed"]))
        assert rec["depth"] == "deep"
        assert path in rec["risky_paths"][risk]

    def test_a_rename_into_a_risky_path_counts(self) -> None:
        rec = recommend(
            file_diff("src/auth/helpers.py", status="renamed", old_path="src/helpers.py")
        )
        assert rec["depth"] == "deep"

    def test_a_large_change(self) -> None:
        rec = recommend(file_diff("pkg/thing.py", lines(1000)))
        assert rec["depth"] == "deep"
        assert any("lines changed" in r for r in rec["reasons"])

    def test_many_files(self) -> None:
        diff = "".join(file_diff(f"pkg/m{i}.py", ["x = 1"]) for i in range(40))
        rec = recommend(diff)
        assert rec["depth"] == "deep"
        assert any("files changed" in r for r in rec["reasons"])


class TestRiskyPathsThatAreNot:
    @pytest.mark.parametrize(
        "path",
        [
            "pkg/author.py",
            "pkg/session_store.py",
            ".env.example",
            "docs/decisions/011-tabs-open-in-the-session-that-made-them.md",
            "docs/how-tokens-are-counted.md",
        ],
    )
    def test_is_not_risky(self, path: str) -> None:
        rec = recommend(file_diff(path, ["changed"]))
        assert rec["risky_paths"] == {}
        assert rec["depth"] == "quick"


class TestDependencies:
    @pytest.mark.parametrize(
        ("path", "added", "removed", "name"),
        [
            ("package.json", ['    "left-pad": "^1.3.0",'], [], "left-pad"),
            ("pyproject.toml", ['    "requests>=2.32",'], [], "requests"),
            ("requirements.txt", ["httpx==0.28.1"], [], "httpx"),
            ("Cargo.toml", ['serde = { version = "1" }'], [], "serde"),
            ("go.mod", ["\tgithub.com/pkg/errors v0.9.1"], [], "github.com/pkg/errors"),
            ("Gemfile", ["gem 'rack'"], [], "rack"),
            ("tools/jq/Brewfile", ['brew "jq"'], [], "jq"),
            (
                "scripts/fetch.py",
                ["# dependencies = [", '#   "pydantic>=2",', "# ]"],
                ["# dependencies = []"],
                "pydantic",
            ),
        ],
    )
    def test_a_new_dependency_is_deep(
        self, path: str, added: list[str], removed: list[str], name: str
    ) -> None:
        rec = recommend(file_diff(path, added, removed))
        assert rec["depth"] == "deep"
        assert name in rec["new_dependencies"][path]

    @pytest.mark.parametrize(
        ("path", "added", "removed"),
        [
            ("package.json", ['    "left-pad": "^1.3.1",'], ['    "left-pad": "^1.3.0",']),
            ("package.json", ['  "version": "2.0.0",'], ['  "version": "1.0.0",']),
            ("pyproject.toml", ['    "Requests>=2.33",'], ['    "requests>=2.32",']),
            ("requirements.txt", ["httpx==0.28.2"], ["httpx==0.28.1"]),
        ],
    )
    def test_a_version_bump_is_not_a_new_dependency(
        self, path: str, added: list[str], removed: list[str]
    ) -> None:
        rec = recommend(file_diff(path, added, removed))
        assert rec["new_dependencies"] == {}

    def test_python_code_that_looks_like_a_requirement_is_not_one(self) -> None:
        rec = recommend(file_diff("pkg/thing.py", ['#   "not-a-dependency",']))
        assert rec["new_dependencies"] == {}

    def test_lockfile_only_points_at_the_dependency_update_step(self) -> None:
        rec = recommend(file_diff("uv.lock", lines(500, "line ")))
        assert rec["lockfile_only"] is True
        assert rec["files_skipped"] == 1
        assert rec["lines_added"] == 0
        assert any("dependency-update" in r for r in rec["reasons"])


class TestParsing:
    def test_skipped_files_do_not_count_toward_size(self) -> None:
        diff = (
            file_diff("pkg/thing.py", ["y = 2"], ["y = 1"])
            + file_diff("package-lock.json", lines(5000, "l "))
            + file_diff("api/__snapshots__/view.snap", lines(5000, "s "))
        )
        rec = recommend(diff)
        assert rec["depth"] == "quick"
        assert (rec["lines_added"], rec["lines_removed"]) == (1, 1)
        assert rec["files_skipped"] == 2

    def test_a_binary_file_is_skipped(self) -> None:
        diff = (
            "diff --git a/img/logo.png b/img/logo.png\n"
            "index 1111111..2222222 100644\n"
            "Binary files a/img/logo.png and b/img/logo.png differ\n"
        )
        rec = recommend(diff)
        assert rec["kinds"] == {"binary": 1}
        assert rec["files_reviewed"] == 0

    def test_content_that_looks_like_a_header_is_counted_as_content(self) -> None:
        tricky = ["-- a SQL comment", "++ not a header", "diff --git a/x b/y", "@@ -1 +1 @@"]
        diff = file_diff("notes/tricky.txt", tricky, tricky)
        rec = recommend(diff)
        assert [f["path"] for f in rec["files"]] == ["notes/tricky.txt"]
        assert (rec["lines_added"], rec["lines_removed"]) == (4, 4)

    def test_git_show_commit_header_is_ignored(self) -> None:
        header = (
            "commit abc123\nAuthor: Alice <alice@example.com>\n\n    diff --git in a message\n\n"
        )
        rec = recommend(header + file_diff("pkg/thing.py", ["y = 2"]))
        assert [f["path"] for f in rec["files"]] == ["pkg/thing.py"]

    def test_a_deleted_file_keeps_its_path(self) -> None:
        rec = recommend(file_diff("pkg/gone.py", removed=["x = 1"], status="deleted"))
        assert rec["files"][0]["path"] == "pkg/gone.py"
        assert rec["files"][0]["status"] == "deleted"

    @settings(max_examples=50, deadline=None)
    @given(
        st.lists(st.text(st.characters(exclude_characters="\n")), max_size=30),
        st.lists(st.text(st.characters(exclude_characters="\n")), max_size=30),
    )
    def test_every_content_line_is_counted_whatever_it_holds(
        self, added: list[str], removed: list[str]
    ) -> None:
        rec = recommend(file_diff("pkg/thing.py", added, removed))
        assert (rec["lines_added"], rec["lines_removed"]) == (len(added), len(removed))


class TestOutput:
    def test_text_output_names_the_depth_and_why(self) -> None:
        result = run(file_diff(".github/workflows/check.yml", ["on: push"]))
        assert result.returncode == 0
        assert result.stdout.startswith("Depth: deep\n")
        assert "risky path (ci): .github/workflows/check.yml" in result.stdout
        assert "guess" in result.stdout

    def test_diff_file_argument(self, tmp_path: Path) -> None:
        path = tmp_path / "change.diff"
        path.write_text(file_diff("pkg/thing.py", ["y = 2"]))
        result = run("", "--diff-file", str(path), "--json")
        assert json.loads(result.stdout)["depth"] == "quick"

    @pytest.mark.parametrize("diff", ["", "   \n", "just some text\nwith no diff\n"])
    def test_no_diff_exits_2_and_never_reads_as_quick(self, diff: str) -> None:
        result = run(diff)
        assert result.returncode == 2
        assert result.stdout == ""
        assert result.stderr.startswith("review_depth: ")

    def test_missing_diff_file_exits_2(self, tmp_path: Path) -> None:
        result = run("", "--diff-file", str(tmp_path / "missing.diff"))
        assert result.returncode == 2
