"""Tests for check_decision_record.py.

The section and rejection checks are pure functions, called in-process on small records. The code
name checks run git, so each of those tests builds a small repo in its own temporary folder.

Run with: uv run --locked pytest tools/agents/config/skills/write-decision-record/scripts/test_check_decision_record.py
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("check_decision_record.py")

spec = importlib.util.spec_from_file_location("check_decision_record", SCRIPT)
assert spec is not None and spec.loader is not None
check_decision_record = importlib.util.module_from_spec(spec)
sys.modules["check_decision_record"] = check_decision_record
spec.loader.exec_module(check_decision_record)


def record(
    *,
    title: str = "# Orders are kept in one database",
    decision: str = "**Decision.** Orders live in one SQLite file.",
    closes: str
    | None = "**What this closes.** Only one process writes. Reopening it means a copy.",
    rejected: str = "- **A server database.** It needs running. This would change if two writers"
    " appeared.",
    extra: str = "",
) -> str:
    parts = [
        title,
        "**Status:** accepted, 2026-12-17",
        "**Context.** The job remembers orders.",
        decision,
        "**Why.** It needs no server.",
        closes,
        extra,
        "**Rejected.**",
        rejected,
        "**Revisit when** two processes write at once.",
    ]
    return "\n\n".join(part for part in parts if part) + "\n"


def no_git(_: list[str]) -> str:
    return ""


def kinds(text: str, git=no_git) -> list[str]:
    return [problem.kind for problem in check_decision_record.check(text, git)]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repo holding a tracked module, an untracked one, an ignored folder and a schema."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "orders").mkdir()
    (tmp_path / "orders" / "store.py").write_text(
        'from typing import NewType\n\nOrderId = NewType("OrderId", int)\n\n'
        "class OrderBook:\n    pass\n\n\ndef record_order() -> None:\n    pass\n"
    )
    (tmp_path / "orders" / "schema.sql").write_text(
        "CREATE TABLE IF NOT EXISTS order_events (id);\n"
    )
    (tmp_path / ".gitignore").write_text("build/\n")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "out.py").write_text("x = 1\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "notes.md").write_text("def described_only_in_docs\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "orders/store.py", ".gitignore"], check=True)
    return tmp_path


def code_kinds(text: str, repo: Path) -> list[str]:
    return kinds(text, check_decision_record.git_in(repo))


# The template


def test_a_record_with_every_section_in_order_passes() -> None:
    assert kinds(record()) == []


def test_a_record_without_a_title_is_refused() -> None:
    assert kinds(record(title="Orders are kept in one database")) == ["no-title"]


def test_a_record_without_what_it_closes_is_refused() -> None:
    assert kinds(record(closes=None)) == ["missing-section"]


def test_sections_out_of_order_are_refused() -> None:
    text = record().replace("**Why.** It needs no server.\n\n", "")
    text = text.replace("**Rejected.**", "**Why.** It needs no server.\n\n**Rejected.**")
    assert kinds(text) == ["section-order"]


def test_a_section_outside_the_template_is_refused() -> None:
    assert kinds(record(extra="**Costs.** Two places to look.")) == ["extra-section"]


def test_a_section_written_twice_is_refused() -> None:
    assert "repeated-section" in kinds(record(extra="**Decision.** Also a second thing."))


# Rejected options


def test_a_rejection_that_says_what_would_reverse_it_passes_across_lines() -> None:
    rejected = (
        "- **A server database.** It needs running.\n  This would change if two writers appeared."
    )
    assert kinds(record(rejected=rejected)) == []


def test_a_rejection_that_does_not_say_what_would_reverse_it_is_refused() -> None:
    assert kinds(record(rejected="- **A server database.** It needs running.")) == [
        "rejection-without-reversal"
    ]


def test_a_decision_that_follows_from_another_may_say_reversing_means_reversing_that_one() -> None:
    rejected = "- **Two databases.** Reversing it means reversing the single-writer decision."
    assert kinds(record(rejected=rejected)) == []


def test_a_sentence_after_the_rejected_section_is_not_part_of_its_last_option() -> None:
    text = record(rejected="- **A server database.** It needs running.").replace(
        "**Revisit when** two processes write at once.",
        "**Revisit when** two processes write at once, which would change the answer.",
    )
    assert kinds(text) == ["rejection-without-reversal"]


def test_a_record_that_rejects_nothing_is_refused() -> None:
    assert kinds(record(rejected="")) == ["no-rejected-option"]


# Code the record names


def test_a_tracked_file_named_in_the_record_is_refused(repo: Path) -> None:
    decision = "**Decision.** Orders live in one SQLite file, opened by `orders/store.py`."
    assert code_kinds(record(decision=decision), repo) == ["names-a-path"]


def test_an_untracked_file_is_refused_like_a_tracked_one(repo: Path) -> None:
    decision = "**Decision.** The schema is `orders/schema.sql`."
    assert code_kinds(record(decision=decision), repo) == ["names-a-path"]


def test_a_folder_of_the_repo_is_refused(repo: Path) -> None:
    decision = "**Decision.** The code lives in `orders/`."
    assert code_kinds(record(decision=decision), repo) == ["names-a-path"]


def test_an_ignored_file_is_not_a_path_of_the_repo(repo: Path) -> None:
    decision = "**Decision.** Builds go in `build/out.py`."
    assert code_kinds(record(decision=decision), repo) == []


@pytest.mark.parametrize(
    "name",
    ["record_order", "record_order()", "OrderBook", "OrderId", "order_events"],
    ids=["function", "call", "class", "constant", "sql-table"],
)
def test_a_name_the_code_defines_is_refused(repo: Path, name: str) -> None:
    decision = f"**Decision.** Every order goes through `{name}`."
    assert code_kinds(record(decision=decision), repo) == ["names-the-code"]


def test_a_tool_the_repo_does_not_define_may_be_named(repo: Path) -> None:
    decision = "**Decision.** A person reads it with `sqlite3`, run as `sqlite3 orders.db`."
    assert code_kinds(record(decision=decision), repo) == []


def test_a_name_defined_only_in_markdown_is_not_code(repo: Path) -> None:
    decision = "**Decision.** See `described_only_in_docs`."
    assert code_kinds(record(decision=decision), repo) == []


def test_code_inside_a_fenced_block_is_not_checked(repo: Path) -> None:
    extra = "**Why.** It needs no server.\n\n```\nsqlite3 `orders/store.py`\n```"
    text = record(extra="").replace("**Why.** It needs no server.", extra)
    assert code_kinds(text, repo) == []


# The command


def test_main_exits_0_on_a_clean_record(repo: Path, tmp_path: Path, capsys) -> None:
    path = repo / "docs" / "0001.md"
    path.write_text(record())
    assert check_decision_record.main([str(path)]) == 0
    assert "every check passed" in capsys.readouterr().out


def test_main_lists_each_problem_and_exits_1(repo: Path, capsys) -> None:
    path = repo / "docs" / "0001.md"
    path.write_text(record(closes=None, decision="**Decision.** See `orders/store.py`."))
    assert check_decision_record.main([str(path)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith(f"{path}:1: missing-section:")
    assert out[1].startswith(f"{path}:7: names-a-path:")
    assert out[-1].endswith(check_decision_record.SENTINEL)


def test_a_draft_outside_any_repo_needs_the_repo_named(tmp_path: Path, capsys) -> None:
    draft = tmp_path / "draft.md"
    draft.write_text(record())
    assert check_decision_record.main([str(draft)]) == 2
    assert "--repo" in capsys.readouterr().err


def test_a_draft_outside_the_repo_is_checked_against_the_repo_it_names(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    draft = tmp_path_factory.mktemp("drafts") / "draft.md"
    draft.write_text(record(decision="**Decision.** See `orders/store.py`."))
    assert check_decision_record.main([str(draft), "--repo", str(repo)]) == 1
