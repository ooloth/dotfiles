"""Tests that the standards files match the themes a scan accepts and the reviewers that grade them.

Run with: uv run --locked pytest tools/agents/tests/test_standards_coverage.py

scan-standards takes one theme per standards file in its argument-hint. A file added to
tools/agents/config/standards/ without a theme there is one a scan can never be asked for, and
nothing else would notice.
"""

from __future__ import annotations

import re
import unittest
from collections import Counter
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
REVIEWER_LIST = "the list under 'The reviewers' in review-code's SKILL.md"
FIELDS = ("Runs", "Grades", "Separate because")
# docs/invariants/skills.md says why.
GRADED_BY_NO_REVIEWER = {"prioritization.md"}
MOST_REVIEWERS = 15
CLAIM = r'"[^"]+"'
GRADE = rf"`([\w-]+\.md)`(?: \(({CLAIM}(?:, {CLAIM})*)\))?"


@dataclass(frozen=True)
class Grade:
    """A standard a reviewer grades: the claims named, or the whole file when none are."""

    standard: str
    claims: tuple[str, ...]


@dataclass(frozen=True)
class Reviewer:
    name: str
    file: str
    grades: tuple[Grade, ...]

    @property
    def text(self) -> str:
        return on_one_line((REVIEW_CODE / "reviewers" / self.file).read_text())


def on_one_line(text: str) -> str:
    return " ".join(text.split())


def section(start: str, end: str) -> str:
    found = re.search(rf"{start}(.*?){end}", (REVIEW_CODE / "SKILL.md").read_text(), re.M | re.S)
    assert found, f"review-code's SKILL.md has nothing between {start!r} and {end!r}"
    return found[1]


def reviewers() -> list[Reviewer]:
    entries = re.split(r"^- ", section(r"^### The reviewers$", r"^##"), flags=re.M)[1:]
    assert entries, f"{REVIEWER_LIST} is empty"
    parsed = [parse_reviewer(entry) for entry in entries]
    problems = [problem for problem in parsed if isinstance(problem, str)]
    assert not problems, "\n".join(problems)
    return [r for r in parsed if isinstance(r, Reviewer)]


def parse_reviewer(entry: str) -> Reviewer | str:
    """The entry's reviewer, or what is wrong with the entry."""
    head, *lines = re.split(r"\n  - ", entry.strip())
    title = re.fullmatch(r"\*\*(.+)\*\* \(`([\w-]+\.md)`, (?:Opus|Sonnet)\)", head)
    if not title:
        return f"an entry starts with its reviewer's name, file and model, not {head!r}"
    fields = [(name, on_one_line(text)) for name, _, text in (x.partition(":") for x in lines)]
    if tuple(name for name, _ in fields) != FIELDS or not all(text for _, text in fields):
        return f"{title[1]} has the fields {fields}, not one filled-in line for each of {FIELDS}"
    grades = parse_grades(dict(fields)["Grades"])
    if grades is None:
        return f"{title[1]}'s Grades line is neither 'no standard' nor standards with quoted claims"
    return Reviewer(title[1], title[2], grades)


def parse_grades(line: str) -> tuple[Grade, ...] | None:
    if line == "no standard":
        return ()
    if not re.fullmatch(rf"{GRADE}(?:, {GRADE})*", line):
        return None
    return tuple(
        Grade(standard, tuple(re.findall(r'"([^"]+)"', claims)))
        for standard, claims in re.findall(GRADE, line)
    )


def claims_in(standard: str) -> set[str]:
    """The bold sentences that open each claim, without the closing full stop."""
    leads = re.findall(r"^\*\*(.+?)\*\*", (STANDARDS / standard).read_text(), re.M | re.S)
    return {on_one_line(lead).rstrip(".") for lead in leads}


class ReviewCodeReviewers(unittest.TestCase):
    def test_every_standard_is_graded_whole_by_exactly_one_reviewer(self) -> None:
        standards = {path.name for path in STANDARDS.glob("*.md")} - GRADED_BY_NO_REVIEWER
        whole = {(g.standard, r.name) for r in reviewers() for g in r.grades if not g.claims}
        owners = {s: sorted(name for graded, name in whole if graded == s) for s in standards}
        self.assertEqual(
            {s: who for s, who in owners.items() if len(who) != 1},
            {},
            f"give each standard one reviewer that grades it whole, in {REVIEWER_LIST}",
        )

    def test_a_claim_graded_by_another_reviewer_is_left_out_by_its_files_owner(self) -> None:
        owner = {g.standard: r for r in reviewers() for g in r.grades if not g.claims}
        moved = [(r, g.standard, c) for r in reviewers() for g in r.grades for c in g.claims]
        times = Counter((standard, claim) for _, standard, claim in moved)
        for grader, standard, claim in moved:
            with self.subTest(standard=standard, claim=claim):
                self.assertIn(claim, claims_in(standard), "no claim opens with these words")
                self.assertEqual(times[standard, claim], 1, "graded by more than one reviewer")
                self.assertIn(f'"{claim}"', grader.text, f"{grader.file} is not sent to it")
                left_out = owner[standard].text.partition("Leave ")[2]
                self.assertIn(f'"{claim}"', left_out, f"{owner[standard].file} still grades it")

    def test_every_reviewer_file_is_listed_and_every_listed_file_exists(self) -> None:
        self.assertEqual(
            sorted(path.name for path in (REVIEW_CODE / "reviewers").glob("*.md")),
            sorted(r.file for r in reviewers()),
        )

    def test_a_reviewer_is_sent_to_exactly_the_standards_its_entry_says_it_grades(self) -> None:
        """Every reviewer that grades a standard reads README.md, for the tiers, so that one says
        nothing."""
        for r in reviewers():
            sent_to = set(re.findall(r"standards/([\w-]+\.md)", r.text)) - {"README.md"}
            with self.subTest(reviewer=r.name):
                self.assertEqual(
                    sorted(sent_to), sorted({g.standard for g in r.grades} - {"README.md"})
                )

    def test_adding_a_reviewer_takes_a_deliberate_edit_here(self) -> None:
        self.assertLessEqual(
            len(reviewers()), MOST_REVIEWERS, "docs/invariants/skills.md says when to add one"
        )

    def test_every_second_message_is_for_a_reviewer_that_gets_one(self) -> None:
        text = section(r"reviewers can get a second message\.\*\*", r"^> Read")
        named = {name for name in re.findall(r"^- \*\*(.+?),\*\*", text, re.M)}
        files = {r.name: r.file for r in reviewers()}
        self.assertEqual(
            sorted(path.name for path in (REVIEW_CODE / "second-messages").glob("*.md")),
            sorted(files.get(name, f"no reviewer named {name}") for name in named),
        )
