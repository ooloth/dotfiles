"""Tests for tools/agents/check-skills.py.

Run with: uv run --locked pytest tools/agents/tests/test_check_skills.py

Each test writes skills into a throwaway git repo and runs check-skills.py against it as a
subprocess, so the checker stays a single file that nothing imports. The repo is needed because the
checker takes its file list from git.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

CHECKER = Path(__file__).resolve().parent.parent / "check-skills.py"
FRONTMATTER = "---\nname: example\ndescription: An example skill.\n---\n\n"


@dataclass(frozen=True)
class Run:
    status: int
    stdout: str


def run_checker(
    files: dict[str, str | bytes],
    *,
    gitignore: str = "",
    tracked: tuple[str, ...] = (),
    extra: dict[str, str] | None = None,
) -> Run:
    """Write `files` into a skills directory inside a fresh git repo and run the checker on it.

    `gitignore` becomes the repo's root .gitignore, as in the dotfiles repo, and each path in
    `tracked` is force-added to the index, so it is tracked even where `gitignore` ignores it.
    `extra`, when given, is written to a `config` directory beside the skills, which the checker is
    also given as an extra instruction directory, as `tools/claude/config` is in the real repo.
    """
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        skills = repo / "skills"
        skills.mkdir()
        subprocess.run(["git", "init", "--quiet", str(repo)], check=True)
        (repo / ".gitignore").write_text(gitignore, encoding="utf-8")
        for name, content in files.items():
            path = skills / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8")
        if tracked:
            subprocess.run(["git", "-C", str(skills), "add", "--force", *tracked], check=True)
        roots = [str(skills)]
        if extra is not None:
            config = repo / "config"
            config.mkdir()
            for name, content in extra.items():
                path = config / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            roots.append(str(config))
        result = subprocess.run(
            ["uv", "run", "--quiet", "--script", str(CHECKER), *roots],
            capture_output=True,
            text=True,
        )
        return Run(result.returncode, result.stdout + result.stderr)


def skill(body: str) -> dict[str, str | bytes]:
    return {"example/SKILL.md": FRONTMATTER + body}


class FixedTmpPaths(unittest.TestCase):
    def test_a_skill_naming_a_fixed_tmp_path_fails_naming_file_line_and_path(self) -> None:
        run = run_checker(skill("Steps:\n\n1. `git diff > /tmp/changes.patch`\n"))
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/SKILL.md:8: names /tmp/changes.patch", run.stdout)

    def test_a_script_inside_a_skill_naming_a_fixed_tmp_path_fails(self) -> None:
        files = skill("Fine.\n") | {"example/scripts/run.py": 'OUT = "/tmp/out.json"\n'}
        run = run_checker(files)
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/scripts/run.py:1: names /tmp/out.json", run.stdout)

    def test_every_fixed_tmp_path_is_reported_not_only_the_first(self) -> None:
        run = run_checker(skill("`/tmp/a`\n`/tmp/b`\n"))
        self.assertIn("names /tmp/a", run.stdout)
        self.assertIn("names /tmp/b", run.stdout)

    def test_other_shared_temp_directories_fail(self) -> None:
        for path in ("/private/tmp/x", "/var/tmp/x"):
            with self.subTest(path=path):
                run = run_checker(skill(f"Write to `{path}`.\n"))
                self.assertEqual(run.status, 1, run.stdout)
                self.assertIn(f"names {path}", run.stdout)

    def test_paths_that_are_not_fixed_tmp_paths_pass(self) -> None:
        for text in (
            'p="$(mktemp -d)/changes.patch"',
            "${TMPDIR:-/tmp}/cache",
            "./build/tmp/x",
            "~/tmp/x",
            "Scratch work never goes in bare `/tmp`.",
        ):
            with self.subTest(text=text):
                run = run_checker(skill(text + "\n"))
                self.assertEqual(run.status, 0, run.stdout)

    def test_compiled_python_caches_are_not_checked(self) -> None:
        files = skill("Fine.\n") | {"example/__pycache__/run.cpython-314.pyc": b"\xff/tmp/x"}
        run = run_checker(files)
        self.assertEqual(run.status, 0, run.stdout)


class MissingFiles(unittest.TestCase):
    """An agent sent to a file that isn't there skips the step or guesses at it."""

    def test_a_path_to_a_missing_file_fails_naming_file_line_and_path(self) -> None:
        run = run_checker(skill("Fine.\nRead `~/.claude/skills/exmaple/SKILL.md` first.\n"))
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn(
            "example/SKILL.md:7: names ~/.claude/skills/exmaple/SKILL.md, which", run.stdout
        )

    def test_both_prefixes_and_both_folders_are_checked(self) -> None:
        for path in (
            "~/.claude/skills/gone/SKILL.md",
            "~/.agents/skills/gone/SKILL.md",
            "~/.claude/standards/gone.md",
            "~/.agents/standards/gone.md",
        ):
            with self.subTest(path=path):
                run = run_checker(skill(f"See {path}.\n"))
                self.assertEqual(run.status, 1, run.stdout)
                self.assertIn(f"names {path}, which", run.stdout)

    def test_a_path_in_an_instruction_file_outside_the_skills_is_checked(self) -> None:
        run = run_checker(
            skill("Fine.\n"), extra={"CLAUDE.md": "See `~/.agents/standards/gone.md`.\n"}
        )
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("config/CLAUDE.md:1: names ~/.agents/standards/gone.md, which", run.stdout)

    def test_a_path_to_a_file_or_folder_that_exists_passes(self) -> None:
        for text in (
            "Read `~/.claude/skills/example/SKILL.md`.",
            "Read ~/.agents/skills/example/SKILL.md.",
            "Look in `~/.claude/skills/example/`.",
            "Look in ~/.claude/skills/example.",
            "Look in `~/.claude/skills/`.",
        ):
            with self.subTest(text=text):
                run = run_checker(skill(text + "\n"))
                self.assertEqual(run.status, 0, run.stdout)

    def test_a_placeholder_passes(self) -> None:
        for path in (
            "~/.agents/standards/<theme>.md",
            "~/.claude/skills/<skill>/scripts/<file>",
            "~/.claude/skills/gone-<name>/SKILL.md",
            "~/.claude/skills/*/SKILL.md",
            "~/.claude/skills/...",
        ):
            with self.subTest(path=path):
                run = run_checker(skill(f"Read `{path}`.\n"))
                self.assertEqual(run.status, 0, run.stdout)

    def test_a_path_named_in_an_archived_file_passes(self) -> None:
        run = run_checker(
            skill("Fine.\n"),
            extra={"@archive/skills/old/SKILL.md": "Run `~/.claude/skills/old/run.py`.\n"},
        )
        self.assertEqual(run.status, 0, run.stdout)

    def test_a_path_to_a_gitignored_file_fails_though_it_is_on_disk(self) -> None:
        files = skill("Read `~/.claude/skills/synced/theirs/SKILL.md`.\n") | {
            "synced/theirs/SKILL.md": FRONTMATTER + "Fine.\n"
        }
        run = run_checker(files, gitignore="skills/synced/\n")
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("names ~/.claude/skills/synced/theirs/SKILL.md, which", run.stdout)


class WhichFilesAreChecked(unittest.TestCase):
    """Git decides, so a gitignored skill, such as a synced third-party one, is never checked."""

    def test_a_gitignored_file_naming_a_fixed_tmp_path_is_not_reported(self) -> None:
        files = skill("Fine.\n") | {"synced/theirs/run.py": 'OUT = "/tmp/out.json"\n'}
        run = run_checker(files, gitignore="skills/synced/\n")
        self.assertEqual(run.status, 0, run.stdout)
        self.assertNotIn("synced/", run.stdout)

    def test_a_gitignored_skill_with_broken_frontmatter_is_not_reported(self) -> None:
        files = skill("Fine.\n") | {"theirs/SKILL.md": "No frontmatter here.\n"}
        run = run_checker(files, gitignore="skills/theirs/\n")
        self.assertEqual(run.status, 0, run.stdout)
        self.assertNotIn("theirs/", run.stdout)

    def test_an_untracked_file_that_is_not_ignored_is_still_reported(self) -> None:
        files = skill("Fine.\n") | {"new/SKILL.md": FRONTMATTER + "`/tmp/new`\n"}
        run = run_checker(files, gitignore="skills/synced/\n")
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("new/SKILL.md:6: names /tmp/new", run.stdout)

    def test_a_tracked_file_inside_an_ignored_folder_is_still_reported(self) -> None:
        files = skill("Fine.\n") | {"synced/kept.md": "`/tmp/kept`\n"}
        run = run_checker(files, gitignore="skills/synced/\n", tracked=("synced/kept.md",))
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("synced/kept.md:1: names /tmp/kept", run.stdout)


class WhatCannotBeChecked(unittest.TestCase):
    def test_a_directory_with_no_skills_fails(self) -> None:
        run = run_checker({})
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("No SKILL.md files found", run.stdout)

    def test_a_file_that_is_not_utf8_text_fails_by_name(self) -> None:
        run = run_checker(skill("Fine.\n") | {"example/logo.bin": b"\xff\xfe\x00"})
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/logo.bin: not UTF-8 text", run.stdout)

    def test_a_skills_directory_outside_a_git_repo_fails_with_a_sentence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                ["uv", "run", "--quiet", "--script", str(CHECKER), tmp],
                capture_output=True,
                text=True,
                env={**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(tmp).parent)},
            )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Can't list the files", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


LAUNCH = 'subprocess.run(["bash", "tools/rex/claude-tab.bash", label, folder, prompt])\n'


class UnattendedTabs(unittest.TestCase):
    def test_a_script_opening_a_tab_without_unattended_fails_naming_the_file(self) -> None:
        files = skill("Fine.\n") | {"example/scripts/open.py": LAUNCH}
        run = run_checker(files)
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn(
            "example/scripts/open.py: opens a Claude tab without --unattended", run.stdout
        )

    def test_bash_scripts_are_checked_too(self) -> None:
        for name in ("open.bash", "open.sh"):
            with self.subTest(name=name):
                files = skill("Fine.\n") | {f"example/scripts/{name}": "bash claude-tab.bash x .\n"}
                run = run_checker(files)
                self.assertEqual(run.status, 1, run.stdout)
                self.assertIn(f"example/scripts/{name}: opens a Claude tab", run.stdout)

    def test_a_script_passing_unattended_passes(self) -> None:
        launch = LAUNCH.replace("folder, prompt", 'folder, "--unattended", prompt')
        run = run_checker(skill("Fine.\n") | {"example/scripts/open.py": launch})
        self.assertEqual(run.status, 0, run.stdout)
        self.assertIn("✅ No skill script opens a Claude tab without --unattended", run.stdout)

    def test_a_mention_only_in_a_comment_does_not_count(self) -> None:
        launch = "# cc.bash takes --unattended\n" + LAUNCH
        run = run_checker(skill("Fine.\n") | {"example/scripts/open.py": launch})
        self.assertEqual(run.status, 1, run.stdout)

    def test_tests_and_instructions_naming_the_launcher_are_not_checked(self) -> None:
        files = skill("Open it with `claude-tab.bash`.\n") | {
            "example/scripts/test_open.py": LAUNCH,
        }
        run = run_checker(files)
        self.assertEqual(run.status, 0, run.stdout)


OPEN_PR = "gh pr create --draft --body-file body.md\n"


class OnlyCreatePrOpensAPr(unittest.TestCase):
    """create-pr is the one way a PR gets opened, so no other instruction file runs gh pr create."""

    def test_a_skill_naming_gh_pr_create_fails_reporting_every_line(self) -> None:
        run = run_checker(skill("Open it:\n\n" + OPEN_PR + "\nOr again:\n" + OPEN_PR))
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/SKILL.md:8: runs `gh pr create`", run.stdout)
        self.assertIn("example/SKILL.md:11: runs `gh pr create`", run.stdout)

    def test_a_script_inside_another_skill_naming_it_fails(self) -> None:
        files = skill("Fine.\n") | {"example/scripts/open.py": f'CMD = "{OPEN_PR.strip()}"\n'}
        run = run_checker(files)
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/scripts/open.py:1: runs `gh pr create`", run.stdout)

    def test_a_skill_posting_to_the_pulls_endpoint_fails(self) -> None:
        run = run_checker(skill("Open it:\n\ngh api repos/o/r/pulls --input pr.json\n"))
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/SKILL.md:8: runs `gh api …/pulls`", run.stdout)

    def test_a_skill_reading_pulls_or_posting_under_one_pr_passes(self) -> None:
        run = run_checker(
            skill(
                "List: gh api 'repos/o/r/pulls?state=open' --paginate\n"
                "Review: gh api repos/o/r/pulls/5/reviews --input review.json\n"
            )
        )
        self.assertEqual(run.status, 0, run.stdout)

    def test_the_create_pr_skill_and_its_scripts_may_name_it(self) -> None:
        files = skill("Fine.\n") | {
            "create-pr/SKILL.md": FRONTMATTER + OPEN_PR,
            "create-pr/scripts/open.py": f'CMD = "{OPEN_PR.strip()}"\n',
        }
        run = run_checker(files)
        self.assertEqual(run.status, 0, run.stdout)
        self.assertIn("✅ Only create-pr opens a PR", run.stdout)

    def test_use_gh_may_list_it(self) -> None:
        files = skill("Fine.\n") | {
            "use-gh/SKILL.md": FRONTMATTER + "`gh pr create`, `gh pr edit`\n"
        }
        run = run_checker(files)
        self.assertEqual(run.status, 0, run.stdout)

    def test_an_extra_instruction_directory_is_checked_with_no_exemptions(self) -> None:
        run = run_checker(
            skill("Fine.\n"),
            extra={"routines/open.md": "Step 13:\n" + OPEN_PR, "use-gh/SKILL.md": OPEN_PR},
        )
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("config/routines/open.md:2: runs `gh pr create`", run.stdout)
        self.assertIn("config/use-gh/SKILL.md:1: runs `gh pr create`", run.stdout)

    def test_a_gitignored_skill_naming_it_is_not_reported(self) -> None:
        files = skill("Fine.\n") | {"synced/theirs/SKILL.md": FRONTMATTER + OPEN_PR}
        run = run_checker(files, gitignore="skills/synced/\n")
        self.assertEqual(run.status, 0, run.stdout)
        self.assertNotIn("synced/", run.stdout)

    def test_an_extra_directory_with_no_files_fails_with_a_sentence(self) -> None:
        run = run_checker(skill("Fine.\n"), extra={})
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("No files found under", run.stdout)
        self.assertNotIn("Traceback", run.stdout)


class Frontmatter(unittest.TestCase):
    def test_a_valid_skill_passes(self) -> None:
        run = run_checker(skill("Fine.\n"))
        self.assertEqual(run.status, 0, run.stdout)
        self.assertIn("✅ All skill frontmatter parses", run.stdout)

    def test_broken_frontmatter_still_fails_with_the_same_message(self) -> None:
        run = run_checker({"example/SKILL.md": "No frontmatter here.\n"})
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/SKILL.md: no YAML frontmatter block", run.stdout)
        self.assertIn("skill(s) have frontmatter a strict loader will reject", run.stdout)


def frontmatter(*lines: str) -> dict[str, str | bytes]:
    return {"example/SKILL.md": "---\n" + "\n".join(lines) + "\n---\n\nBody.\n"}


class CutValues(unittest.TestCase):
    """A space before # starts a YAML comment, so an unquoted value silently loses the rest."""

    def test_a_description_cut_by_a_comment_fails_quoting_what_was_dropped(self) -> None:
        run = run_checker(
            frontmatter("name: example", "description: Merge one PR ('merge #305') and more")
        )
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/SKILL.md: description loses", run.stdout)
        self.assertIn("#305') and more", run.stdout)

    def test_the_same_cut_in_another_key_fails(self) -> None:
        run = run_checker(
            frontmatter("name: example", "description: Fine.", "argument-hint: run #3 first")
        )
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("argument-hint loses", run.stdout)
        self.assertIn("#3 first", run.stdout)

    def test_values_yaml_keeps_whole_pass(self) -> None:
        for line in (
            "description: merge example-app#305 when asked",
            "description: 'see #12 for why'",
            'description: "see #12 for why"',
            "disable-model-invocation: true",
        ):
            with self.subTest(line=line):
                lines = ("name: example", line)
                if not line.startswith("description"):
                    lines += ("description: Fine.",)
                run = run_checker(frontmatter(*lines))
                self.assertEqual(run.status, 0, run.stdout)

    def test_a_plain_value_continued_on_the_next_line_passes(self) -> None:
        run = run_checker(
            frontmatter("name: example", "description: Starts here", "  and goes on.")
        )
        self.assertEqual(run.status, 0, run.stdout)

    def test_a_block_value_with_a_hash_passes(self) -> None:
        run = run_checker(frontmatter("name: example", "description: >-", "  see #12 for why"))
        self.assertEqual(run.status, 0, run.stdout)


def pinned(lines: str) -> dict[str, str | bytes]:
    """A skill whose frontmatter adds `lines`, such as `model: haiku`."""
    frontmatter = f"name: example\ndescription: An example skill.\n{lines}"
    return {"example/SKILL.md": f"---\n{frontmatter}\n---\n\nBody.\n"}


class SessionPins(unittest.TestCase):
    """Without context: fork, a skill's model and effort apply to the session that loaded it."""

    def test_a_model_below_opus_without_fork_fails_naming_file_and_key(self) -> None:
        run = run_checker(pinned("model: haiku"))
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/SKILL.md: model: haiku", run.stdout)

    def test_an_effort_below_high_without_fork_fails_naming_file_and_key(self) -> None:
        run = run_checker(pinned("effort: low"))
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("example/SKILL.md: effort: low", run.stdout)

    def test_an_effort_failure_does_not_advise_a_cheaper_model(self) -> None:
        run = run_checker(pinned("effort: low"))
        self.assertNotIn("cheaper model", run.stdout)

    def test_a_full_opus_id_fails_asking_for_the_alias(self) -> None:
        run = run_checker(pinned("model: claude-opus-5-5"))
        self.assertEqual(run.status, 1, run.stdout)
        self.assertIn("alias", run.stdout)

    def test_any_pin_with_fork_passes(self) -> None:
        run = run_checker(pinned("model: haiku\neffort: low\ncontext: fork"))
        self.assertEqual(run.status, 0, run.stdout)

    def test_opus_at_high_effort_without_fork_passes(self) -> None:
        run = run_checker(pinned("model: opus\neffort: high"))
        self.assertEqual(run.status, 0, run.stdout)

    def test_inherit_without_fork_passes(self) -> None:
        run = run_checker(pinned("model: inherit"))
        self.assertEqual(run.status, 0, run.stdout)
