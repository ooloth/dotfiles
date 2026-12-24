"""Tests that every standards file is reached by the skill that scans for it and graded by one
reviewer in the skill that reviews changes.

Run with: uv run --locked pytest tools/agents/tests/test_standards_coverage.py

scan-standards takes one theme per standards file in its argument-hint. A file added to
tools/agents/config/standards/ without a theme there is one a scan can never be asked for, and
nothing else would notice.

review-code lists its reviewers once, in SKILL.md, with the standards each one grades. A standard no
reviewer grades is never checked in a review, and one two reviewers grade is read twice. Linting runs
this file as well as the full tests, because a commit that edits only Markdown may skip those.
"""

from __future__ import annotations

import re
import unittest
from dataclasses import dataclass
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config"
STANDARDS = CONFIG / "standards"
SCAN_STANDARDS = CONFIG / "skills" / "scan-standards" / "SKILL.md"


def argument_hint_themes() -> set[str]:
    match = re.search(r"^argument-hint: '\[([^\]]*)\]", SCAN_STANDARDS.read_text(), re.MULTILINE)
    assert match, f"{SCAN_STANDARDS} has no argument-hint listing themes"
    return {theme.strip() for theme in match[1].split("|")}


class ScanStandardsThemes(unittest.TestCase):
    def test_every_standards_file_is_a_theme_scan_standards_accepts(self) -> None:
        files = {path.stem for path in STANDARDS.glob("*.md") if path.name != "README.md"}
        self.assertTrue(files, f"no standards files found in {STANDARDS}")
        self.assertEqual(sorted(files - argument_hint_themes()), [])

    def test_every_theme_scan_standards_accepts_has_a_standards_file(self) -> None:
        files = {path.stem for path in STANDARDS.glob("*.md")}
        self.assertEqual(sorted(argument_hint_themes() - files), [])


REVIEW_CODE = CONFIG / "skills" / "review-code"
FIELDS = ("Runs", "Grades", "Separate because")
# prioritization.md grades rankings of work, which a diff rarely holds.
GRADED_BY_NO_REVIEWER = {"prioritization.md"}


@dataclass(frozen=True)
class Reviewer:
    """One entry of the list of reviewers in review-code's SKILL.md."""

    name: str
    file: str
    fields: dict[str, str]

    @property
    def graded(self) -> set[str]:
        return set(re.findall(r"`([\w-]+\.md)`", self.fields["Grades"]))

    @property
    def graded_whole(self) -> set[str]:
        """A standard graded in part is followed by the part in brackets."""
        return set(re.findall(r"`([\w-]+\.md)`(?!\s\()", self.fields["Grades"]))


def reviewers() -> list[Reviewer]:
    section = re.search(
        r"^### The reviewers$(.*?)^##", (REVIEW_CODE / "SKILL.md").read_text(), re.M | re.S
    )
    assert section, "review-code's SKILL.md has no section headed 'The reviewers'"
    entries = re.split(r"^- ", section[1], flags=re.M)[1:]
    assert entries, "the section headed 'The reviewers' lists none"
    return [reviewer(entry) for entry in entries]


def reviewer(entry: str) -> Reviewer:
    head, *lines = re.split(r"\n  - ", entry.strip())
    title = re.fullmatch(r"\*\*(.+)\*\* \(`([\w-]+\.md)`, (?:Opus|Sonnet)\)", head)
    assert title, f"a reviewer's entry starts with its name, file and model, not {head!r}"
    fields = {name: " ".join(text.split()) for name, _, text in (x.partition(": ") for x in lines)}
    assert tuple(fields) == FIELDS, f"{title[1]} has the fields {tuple(fields)}, not {FIELDS}"
    return Reviewer(title[1], title[2], fields)


class ReviewCodeReviewers(unittest.TestCase):
    def test_every_standard_is_graded_whole_by_exactly_one_reviewer(self) -> None:
        standards = {path.name for path in STANDARDS.glob("*.md")} - GRADED_BY_NO_REVIEWER
        owners = {s: [r.name for r in reviewers() if s in r.graded_whole] for s in standards}
        self.assertEqual({s: who for s, who in owners.items() if len(who) != 1}, {})

    def test_every_reviewer_file_is_listed_and_every_listed_file_exists(self) -> None:
        self.assertEqual(
            sorted(path.name for path in (REVIEW_CODE / "reviewers").glob("*.md")),
            sorted(r.file for r in reviewers()),
        )

    def test_every_reviewer_says_why_no_other_reviewer_can_ask_its_question(self) -> None:
        self.assertEqual([r.name for r in reviewers() if not r.fields["Separate because"]], [])

    def test_a_reviewer_is_sent_to_exactly_the_standards_its_entry_says_it_grades(self) -> None:
        """Every reviewer reads README.md, for the tiers, so naming it says nothing."""
        for r in reviewers():
            text = (REVIEW_CODE / "reviewers" / r.file).read_text()
            sent_to = set(re.findall(r"standards/([\w-]+\.md)", text))
            with self.subTest(reviewer=r.name):
                self.assertEqual(sorted(sent_to - {"README.md"}), sorted(r.graded - {"README.md"}))
