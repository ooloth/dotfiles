"""Black-box tests for check_unread.py.

Each test builds a throwaway git repo, commits the files it needs, and runs the script as a
subprocess from inside it, so the script stays a single file and no test touches a real repo.

Run:
  bash scripts/checks/tests.bash tools/agents/config/skills/commit/scripts/test_check_unread.py
"""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("check_unread.py")


def make_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init"],
        cwd=repo,
        check=True,
    )
    return repo


def run(repo: Path, *paths: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *paths],
        cwd=repo,
        capture_output=True,
        text=True,
    )


BASE = {"CLAUDE.md": "# Notes\n", "app/main.py": "print('hi')\n"}


def test_markdown_nothing_reads_exits_0(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, BASE)
    result = run(repo, "CLAUDE.md")
    assert result.returncode == 0, result.stdout + result.stderr


def test_non_markdown_path_exits_1_and_names_it(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, BASE)
    result = run(repo, "CLAUDE.md", "app/main.py")
    assert result.returncode == 1
    assert "app/main.py" in result.stdout


@pytest.mark.parametrize("name", ["README.markdown", "NOTES.MD", "notes.txt"])
def test_other_prose_extensions_are_not_trusted(tmp_path: Path, name: str) -> None:
    repo = make_repo(tmp_path, {**BASE, name: "x\n"})
    assert run(repo, name).returncode == 1


def test_test_that_opens_the_file_by_name_exits_1(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        {
            **BASE,
            "DEPLOYMENT.md": "# Deploy\n",
            "tests/test_docs.py": 'GUIDE = ROOT / "DEPLOYMENT.md"\n',
        },
    )
    result = run(repo, "DEPLOYMENT.md")
    assert result.returncode == 1
    assert "tests/test_docs.py:1" in result.stdout


def test_file_named_by_its_full_path_exits_1(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        {**BASE, "docs/guide.md": "x\n", "check.sh": "cat 'docs/guide.md'\n"},
    )
    assert run(repo, "docs/guide.md").returncode == 1


@pytest.mark.parametrize(
    "line",
    [
        "# --frozen, per CLAUDE.md: a plain uv run re-resolves\n",
        '"""Recorded as EXAMPLE-CYCLE in ``CLAUDE.md``."""\n',
        "// see CLAUDE.md for why\n",
    ],
)
def test_comment_citing_the_file_does_not_count_as_a_read(tmp_path: Path, line: str) -> None:
    repo = make_repo(tmp_path, {**BASE, "app/cite.py": line})
    result = run(repo, "CLAUDE.md")
    assert result.returncode == 0, result.stdout


EVERY_MARKDOWN_READERS = [
    'open(f"{name}.md")\n',
    'for p in ROOT.rglob("*.md"):\n',
    "files: '**/*.md'\n",
    'if path.suffix == ".md":\n',
    "if name.endswith('.md'):\n",
    "files: \\.md$\n",
    'DOC = re.compile(r"[^/]+\\.mdx?")\n',
]


@pytest.mark.parametrize("line", EVERY_MARKDOWN_READERS)
def test_reader_of_every_markdown_file_exits_1_for_an_added_file(tmp_path: Path, line: str) -> None:
    repo = make_repo(tmp_path, {**BASE, "scripts/lint.py": line})
    (repo / "NEW.md").write_text("x\n")
    result = run(repo, "NEW.md")
    assert result.returncode == 1, result.stdout
    assert "scripts/lint.py:1" in result.stdout


@pytest.mark.parametrize("line", EVERY_MARKDOWN_READERS)
def test_reader_of_every_markdown_file_does_not_count_for_an_edit_in_place(
    tmp_path: Path, line: str
) -> None:
    repo = make_repo(tmp_path, {**BASE, "scripts/lint.py": line})
    (repo / "CLAUDE.md").write_text("# Notes, edited\n")
    result = run(repo, "CLAUDE.md")
    assert result.returncode == 0, result.stdout


def test_reader_of_the_parent_directory_exits_1_for_an_added_file(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        {**BASE, "check.py": 'for f in Path("docs/questions").iterdir():\n'},
    )
    (repo / "docs/questions").mkdir(parents=True)
    (repo / "docs/questions/q1.md").write_text("x\n")
    assert run(repo, "docs/questions/q1.md").returncode == 1


def test_reader_of_the_parent_directory_exits_1_for_a_deleted_file(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        {
            **BASE,
            "docs/questions/q1.md": "x\n",
            "check.py": 'for f in Path("docs/questions").iterdir():\n',
        },
    )
    (repo / "docs/questions/q1.md").unlink()
    assert run(repo, "docs/questions/q1.md").returncode == 1


def test_reader_of_the_parent_directory_does_not_count_for_an_edit_in_place(
    tmp_path: Path,
) -> None:
    repo = make_repo(
        tmp_path,
        {
            **BASE,
            "docs/questions/q1.md": "x\n",
            "check.py": 'for f in Path("docs/questions").iterdir():\n',
        },
    )
    (repo / "docs/questions/q1.md").write_text("y\n")
    result = run(repo, "docs/questions/q1.md")
    assert result.returncode == 0, result.stdout
    assert "edited in place" in result.stdout


def test_a_path_that_exists_nowhere_exits_2(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, BASE)
    result = run(repo, "MISSING.md")
    assert result.returncode == 2
    assert "MISSING.md" in result.stderr


DOTFILES_SHAPE = {
    **BASE,
    "tools/agents/config/standards/example-standard.md": "# Security\n",
    "tools/agents/config/standards/other-standard.md": "# Testing\n",
    "tools/agents/link.bash": 'symlink "${DOTFILES}/tools/agents/config/standards" "${HOME}/.agents"\n',
    "tools/agents/tests/test_standards_coverage.py": (
        'STANDARDS = CONFIG / "standards"\nfiles = {path.stem for path in STANDARDS.glob("*.md")}\n'
    ),
    "scripts/checks/docs.py": '["git", "ls-files", "--", "*.md"]\n',
}


def test_editing_a_standards_file_in_place_skips_the_suite_in_a_repo_shaped_like_dotfiles(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path, DOTFILES_SHAPE)
    path = repo / "tools/agents/config/standards/example-standard.md"
    path.write_text("# Security\n\nA new claim.\n")
    result = run(repo, "tools/agents/config/standards/example-standard.md")
    assert result.returncode == 0, result.stdout


def test_adding_a_standards_file_runs_the_suite_in_a_repo_shaped_like_dotfiles(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path, DOTFILES_SHAPE)
    (repo / "tools/agents/config/standards/added-standard.md").write_text("# New\n")
    result = run(repo, "tools/agents/config/standards/added-standard.md")
    assert result.returncode == 1
    assert "tools/agents/tests/test_standards_coverage.py" in result.stdout


def test_mentions_inside_other_markdown_are_ignored(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, {**BASE, "README.md": 'See "CLAUDE.md" and `*.md`.\n'})
    assert run(repo, "CLAUDE.md").returncode == 0


def test_dots_in_the_name_are_literal(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        {**BASE, "my.notes.md": "x\n", "app/x.py": 'open("myXnotes.md")\n'},
    )
    assert run(repo, "my.notes.md").returncode == 0


def test_a_new_untracked_file_is_checked_too(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, {**BASE, "tests/t.py": 'read("NEW.md")\n'})
    (repo / "NEW.md").write_text("x\n")
    assert run(repo, "NEW.md").returncode == 1


def test_no_paths_exits_2(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, BASE)
    assert run(repo).returncode == 2


def test_outside_a_git_repo_exits_2(tmp_path: Path) -> None:
    (tmp_path / "x.md").write_text("x\n")
    assert run(tmp_path, "x.md").returncode == 2


def test_a_symlinked_path_is_checked_under_its_own_name(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, {**BASE, "app/load.py": 'open("AGENTS.md")\n'})
    (repo / "AGENTS.md").symlink_to("CLAUDE.md")
    subprocess.run(["git", "add", "AGENTS.md"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "link"],
        cwd=repo,
        check=True,
    )
    (repo / "CLAUDE.md").write_text("# Notes, edited\n")
    result = run(repo, "AGENTS.md")
    assert result.returncode == 1, result.stdout
    assert "AGENTS.md" in result.stdout


def test_a_path_outside_the_repo_exits_2(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, BASE)
    outside = tmp_path / "elsewhere.md"
    outside.write_text("x\n")
    result = run(repo, str(outside))
    assert result.returncode == 2
    assert "Traceback" not in result.stderr


def test_a_file_removed_from_the_index_counts_as_removed(tmp_path: Path) -> None:
    repo = make_repo(
        tmp_path,
        {
            **BASE,
            "docs/questions/q1.md": "x\n",
            "check.py": 'for f in Path("docs/questions").iterdir():\n',
        },
    )
    subprocess.run(["git", "rm", "-q", "--cached", "docs/questions/q1.md"], cwd=repo, check=True)
    assert run(repo, "docs/questions/q1.md").returncode == 1


def test_a_path_given_twice_is_reported_once(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, BASE)
    result = run(repo, "CLAUDE.md", "CLAUDE.md")
    assert result.returncode == 0
    assert result.stdout.count("CLAUDE.md") == 2, result.stdout
