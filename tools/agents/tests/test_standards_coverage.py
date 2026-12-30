"""Tests that the standards files match the themes a scan accepts and the reviewers that grade them.

Run with: uv run --locked pytest tools/agents/tests/test_standards_coverage.py

scan-standards takes one theme per standards file in its argument-hint. A file added to
tools/agents/config/standards/ without a theme there is one a scan can never be asked for, and
nothing else would notice.

review-code reads `dependency-updates.md` and `posting.md` only when it needs them, so the places in
SENT_FROM, posting.md and review-converge are checked for the pointers that send a review to them.
Each Step that dependency-updates.md, posting.md and review-converge cite is checked to exist in
SKILL.md, and so is each name in CITED that posting.md, review-converge or the factory relies on.

Each pointer in a shared skill or standard that is written in one of the two ways QUOTED matches is
checked to name a file that exists and to quote words that file still has.
"""

from __future__ import annotations

import re
import subprocess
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
    return [entry for entry in parsed if isinstance(entry, Reviewer)]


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


def owns(reviewer: Reviewer, standard: str) -> bool:
    return any(grade.standard == standard and not grade.claims for grade in reviewer.grades)


def claims_in(standard: str) -> set[str]:
    """The bold sentences that open each claim, without the closing full stop."""
    leads = re.findall(r"^\*\*(.+?)\*\*", (STANDARDS / standard).read_text(), re.M | re.S)
    return {on_one_line(lead).rstrip(".") for lead in leads}


# A pointer that quotes another file's words: "<words>" in `file.md`, or `file.md`'s Must "<words>".
QUOTED = re.compile(
    r'"(?P<words>[^"]+)" in `(?P<file>[^`\s]+\.md)`'
    r"|`(?P<owner>[^`\s]+\.md)`'s (?:Must|Should|Consider|claim)s? \"(?P<owned>[^\"]+)\""
)


class QuotedPointers(unittest.TestCase):
    def test_every_quoted_pointer_finds_its_words_in_the_file_it_names(self) -> None:
        checked: set[str] = set()
        for path in shared_markdown():
            for pointer in QUOTED.finditer(on_one_line(path.read_text())):
                words = (pointer["words"] or pointer["owned"]).rstrip(".,")
                name = pointer["file"] or pointer["owner"]
                checked.add(words)
                with self.subTest(file=str(path.relative_to(CONFIG)), quotes=words):
                    target = pointed_at(path, name)
                    self.assertTrue(target.is_file(), f"{name} is not a shared skill or standard")
                    self.assertTrue(
                        words in on_one_line(target.read_text()),
                        f"{name} no longer has these words, so update the pointer",
                    )
        for relied_on in (
            "A choice between a simpler option and a fuller one compares two futures",
            "Judge each part the design adds",
        ):
            self.assertIn(relied_on, checked, "QUOTED no longer matches the pointers to this")


def shared_markdown() -> list[Path]:
    """Every Markdown file git tracks or would track in the shared skills and standards."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "*.md"],
        cwd=CONFIG,
        capture_output=True,
        text=True,
        check=True,
    )
    return sorted(
        path for name in listed.stdout.split("\0") if name and (path := CONFIG / name).is_file()
    )


def pointed_at(source: Path, name: str) -> Path:
    """The file a pointer names. A bare name is a file beside the pointer, or else a standard."""
    shared = name.replace("~/.agents/", f"{CONFIG}/").replace("~/.claude/", f"{CONFIG}/")
    if "<skill-base-dir>" in shared:
        skill = CONFIG / "skills" / source.relative_to(CONFIG / "skills").parts[0]
        shared = shared.replace("<skill-base-dir>", str(skill))
    beside = source.parent / shared
    return beside if beside.is_file() else STANDARDS / shared


class ReviewCodeReviewers(unittest.TestCase):
    def test_every_standard_is_graded_whole_by_exactly_one_reviewer(self) -> None:
        standards = {path.name for path in STANDARDS.glob("*.md")} - GRADED_BY_NO_REVIEWER
        owners = {
            standard: [reviewer.file for reviewer in reviewers() if owns(reviewer, standard)]
            for standard in standards
        }
        self.assertEqual(
            {standard: files for standard, files in owners.items() if len(files) != 1},
            {},
            f"give each standard one reviewer that grades it whole, in {REVIEWER_LIST}",
        )

    def test_a_claim_the_list_moves_opens_a_claim_in_its_standard_and_moves_once(self) -> None:
        moved = Counter(
            (grade.standard, claim)
            for reviewer in reviewers()
            for grade in reviewer.grades
            for claim in grade.claims
        )
        for (standard, claim), times in moved.items():
            with self.subTest(standard=standard, claim=claim):
                self.assertIn(
                    claim, claims_in(standard), "no claim's bold sentence is exactly this"
                )
                self.assertEqual(times, 1, "given to more than one reviewer")

    def test_a_reviewer_quotes_exactly_the_claims_the_list_moves_to_it_or_from_it(self) -> None:
        """A partial grader quotes the claims it grades, and an owner those it leaves out. A quoted
        claim the list does not move is one nobody grades, or two reviewers do."""
        everyone = reviewers()
        for reviewer in everyone:
            quoted = set(re.findall(r'"([^"]+)"', reviewer.text))
            for grade in reviewer.grades:
                moved_away = {
                    claim
                    for other in everyone
                    for theirs in other.grades
                    if other != reviewer and theirs.standard == grade.standard
                    for claim in theirs.claims
                }
                expected = set(grade.claims) or moved_away
                with self.subTest(reviewer=reviewer.name, standard=grade.standard):
                    self.assertEqual(quoted & claims_in(grade.standard), expected)

    def test_an_owner_is_told_to_leave_the_claims_it_quotes(self) -> None:
        everyone = reviewers()
        for reviewer in everyone:
            left = " ".join(re.findall(r'Leave (?:these claims )?(?:to |")[^.]*\.', reviewer.text))
            for grade in reviewer.grades:
                for claim in set(re.findall(r'"([^"]+)"', reviewer.text)) & claims_in(
                    grade.standard
                ):
                    if not grade.claims:
                        with self.subTest(reviewer=reviewer.name, claim=claim):
                            self.assertIn(f'"{claim}"', left)

    def test_every_reviewer_file_is_listed_and_every_listed_file_exists(self) -> None:
        self.assertEqual(
            sorted(path.name for path in (REVIEW_CODE / "reviewers").glob("*.md")),
            sorted(reviewer.file for reviewer in reviewers()),
        )

    def test_a_reviewer_is_sent_to_exactly_the_standards_its_entry_says_it_grades(self) -> None:
        """Every reviewer that grades a standard reads README.md, for the tiers, so that one says
        nothing."""
        for reviewer in reviewers():
            sent_to = set(re.findall(r"standards/([\w-]+\.md)", reviewer.text)) - {"README.md"}
            with self.subTest(reviewer=reviewer.name):
                self.assertEqual(
                    sorted(sent_to),
                    sorted({grade.standard for grade in reviewer.grades} - {"README.md"}),
                )

    def test_adding_a_reviewer_takes_a_deliberate_edit_here(self) -> None:
        self.assertLessEqual(
            len(reviewers()), MOST_REVIEWERS, "docs/invariants/skills.md says when to add one"
        )

    def test_every_second_message_is_for_a_reviewer_that_gets_one(self) -> None:
        text = section(r"reviewers can get a second message\.\*\*", r"^> Read")
        named = set(re.findall(r"^- \*\*(.+?),\*\*", text, re.M))
        files = {reviewer.name: reviewer.file for reviewer in reviewers()}
        self.assertEqual(
            sorted(path.name for path in (REVIEW_CODE / "second-messages").glob("*.md")),
            sorted(files.get(name, f"no reviewer named {name}") for name in named),
        )


CONVERGE = CONFIG / "skills" / "review-converge" / "SKILL.md"
POSTING = REVIEW_CODE / "posting.md"
BUILD = CONFIG / "skills" / "factory-ticket-to-pr" / "build.md"
# Each name another file relies on, and how SKILL.md writes it.
CITED = {
    POSTING: {
        "What each Approach verdict does": "**What each Approach verdict does.**",
        "What each design call does": "**What each design call does.**",
        "What each finding does": "**What each finding does.**",
        "Tickets for what stays unfixed": "**Tickets for what stays unfixed.**",
    },
    CONVERGE: {
        "What each Approach verdict does": "**What each Approach verdict does.**",
        "Your call": "### Your call",
    },
    BUILD: {
        "What each Approach verdict does": "**What each Approach verdict does.**",
        "**Question:**": "starts its Action with **Question:**",
    },
}
# Where a review is sent to each file it reads on demand, or to the shared rules.
FIRST_SECTION = "Files to read when they are needed"
SENT_FROM = {
    FIRST_SECTION: [
        "dependency-updates.md",
        "posting.md",
        "shared-rules.md",
    ],
    "When this session built the change": ["dependency-updates.md", "shared-rules.md"],
    "Step 1: Determine scope": ["shared-rules.md"],
    "Step 1a: Dependency updates": ["dependency-updates.md"],
    "Step 3.7: Grade again, blind, whatever would hold the merge": ["shared-rules.md"],
    # Before the report, and again before a fix.
    "Step 4: Present findings": ["dependency-updates.md", "posting.md", "dependency-updates.md"],
    "Step 5: Post review (PR scope only)": ["dependency-updates.md", "posting.md"],
}


class ReviewCodeFilesReadWhenNeeded(unittest.TestCase):
    def assert_names(self, place: str, text: str, file: str, times: int = 1) -> None:
        path = f"~/.agents/skills/review-code/{file}"
        self.assertTrue(
            text.count(f"{path}`") >= times,
            f"{place} no longer names {path} {times}x, so a review there runs without its rules",
        )

    def test_each_section_that_needs_a_file_sends_the_review_to_it(self) -> None:
        for heading, files in SENT_FROM.items():
            # Step 4's report template holds a "## Code Review" line, which doesn't end the section.
            text = section(rf"^## {re.escape(heading)}$", r"(?:^## (?!Code Review)|\Z)")
            for file, times in Counter(files).items():
                with self.subTest(heading=heading, file=file):
                    self.assert_names(f"review-code's {heading!r}", text, file, times)

    def test_posting_and_review_converge_send_the_review_to_the_dependency_rules(self) -> None:
        for path in (REVIEW_CODE / "posting.md", CONVERGE):
            with self.subTest(path=path.parent.name + "/" + path.name):
                self.assert_names(path.name, path.read_text(), "dependency-updates.md")

    def test_the_list_of_files_to_read_comes_first(self) -> None:
        """After a compaction Claude Code can keep only the start of a skill
        (https://code.claude.com/docs/en/skills, read 2026-12-28), so the rule to read the rest
        again has to be there."""
        headings = re.findall(r"^## (.+)$", (REVIEW_CODE / "SKILL.md").read_text(), re.M)
        self.assertEqual(headings[0], FIRST_SECTION)

    def test_every_file_beside_skill_md_is_one_it_names(self) -> None:
        files = {path.name for path in REVIEW_CODE.glob("*.md")} - {"SKILL.md"}
        self.assertTrue(files, f"no files found beside {REVIEW_CODE / 'SKILL.md'}")
        named = re.findall(r"review-code/([\w-]+\.md)", (REVIEW_CODE / "SKILL.md").read_text())
        self.assertEqual(
            sorted(files - set(named)),
            [],
            "SKILL.md never sends a review to these files: add them to its first section",
        )

    def test_every_step_cited_outside_skill_md_is_in_it(self) -> None:
        headings = set(re.findall(r"^#+ (Step \d\w?(?:\.\d)?):", self.skill(), re.M))
        for path in (REVIEW_CODE / "dependency-updates.md", POSTING, CONVERGE):
            name = f"{path.parent.name}/{path.name}"
            cited = set(re.findall(r"\bStep \d\w?(?:\.\d)?\b", on_one_line(path.read_text())))
            self.assertTrue(cited, f"{name} cites no Step, so this checked nothing")
            for step in sorted(cited):
                with self.subTest(file=name, cites=step):
                    self.assertTrue(
                        step in headings, f"{name} cites {step}, which SKILL.md does not have"
                    )

    def test_every_name_another_file_relies_on_is_in_skill_md(self) -> None:
        skill = on_one_line(self.skill())
        for path, names in CITED.items():
            text = on_one_line(path.read_text())
            for name, as_written in names.items():
                with self.subTest(file=f"{path.parent.name}/{path.name}", name=name):
                    self.assertIn(name, text, "the file no longer cites this name")
                    self.assertIn(as_written, skill, "SKILL.md no longer has what the file cites")

    def test_posting_md_cites_the_verdict_and_call_rules_by_their_names(self) -> None:
        posting = on_one_line(POSTING.read_text())
        cited = set(re.findall(r"\bWhat \w+ (?:design call|Approach verdict) \w+", posting))
        self.assertEqual(
            cited - set(CITED[POSTING]), set(), "posting.md cites a rule by a name nobody listed"
        )

    def test_the_severity_section_other_files_point_to_is_in_the_shared_rules(self) -> None:
        self.assertIn("\n## Severity\n", (REVIEW_CODE / "shared-rules.md").read_text())

    def skill(self) -> str:
        return (REVIEW_CODE / "SKILL.md").read_text()
