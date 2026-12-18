#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Say whether a decision record keeps to its template and names none of the code that carries it out.

The write-decision-record skill runs this on every record it writes or revises. A record that
names a file, function or table goes stale at the next rename while the decision still holds, and
a reader can't tell a stale record from a reopened decision, so these are found by checking:

  The record
    starts with a `# ` title
    has each section once, in this order: Status, Context, Decision, Why, What this closes,
      Rejected, Revisit when, each opening a paragraph with its bold label, such as **Why.**
    has no other bold-labelled section, since what one would hold belongs in one of those
    lists at least one rejected option, and each says what would reverse it ("would change",
      or "reversing" for a decision that follows from another)

  Each piece of inline code outside a code block
    is not a path in the record's repo, tracked or untracked but not ignored
    is not a name the repo's code defines: a function, class, type or constant, or a SQL table,
      view, index or trigger

Usage:
  check_decision_record.py <record.md> [--repo <path>]

  --repo is the repo whose code the record governs. It defaults to the repo holding the record, so
  a draft kept outside the repo, such as in a `mktemp -d` folder, needs it.

Exit codes:
  0  every check passed
  1  each problem is printed as `<file>:<line>: <kind>: <what>. Fix: <how>`, and the last line ends
     `commit nothing until then`, which tells this list from uv failing with exit 1
  2  a check could not run (git missing or failing, the file unreadable, no repo found), or the
     script crashed; stderr says which. Never read this as 0.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NewType

LineNumber = NewType("LineNumber", int)  # 1-based, as an editor shows it
ExitCode = NewType("ExitCode", int)  # the codes the module docstring lists

SENTINEL = "commit nothing until then"
SECTIONS = ("Status", "Context", "Decision", "Why", "What this closes", "Rejected", "Revisit when")
SECTION_LABEL = re.compile(r"^\*\*([^*]+?)[.:]?\*\*")
INLINE_CODE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
REVERSAL = re.compile(r"would change|revers", re.IGNORECASE)

# Runs git in the repo with these arguments and returns its stdout; raises CalledProcessError.
Git = Callable[[list[str]], str]


@dataclass(frozen=True)
class Problem:
    """One thing to fix, at a line of the record."""

    line: LineNumber
    kind: str
    what: str
    fix: str


@dataclass(frozen=True)
class Section:
    name: str
    line: LineNumber


@dataclass(frozen=True)
class CodeSpan:
    text: str
    line: LineNumber


def prose_lines(text: str) -> list[tuple[LineNumber, str]]:
    """The record's lines outside fenced code blocks, with their line numbers."""
    lines: list[tuple[LineNumber, str]] = []
    fenced = False
    for number, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            lines.append((LineNumber(number), line))
    return lines


def sections(text: str) -> list[Section]:
    found: list[Section] = []
    for number, line in prose_lines(text):
        match = SECTION_LABEL.match(line)
        if match:
            found.append(Section(match.group(1).strip(), number))
    return found


def check_title(text: str) -> list[Problem]:
    first = next(((n, line) for n, line in prose_lines(text) if line.strip()), None)
    if first is None or not first[1].startswith("# "):
        where = LineNumber(first[0] if first else 1)
        return [
            Problem(
                where,
                "no-title",
                "the record does not start with a `# ` title",
                "start it with a title stating the decision as a claim",
            )
        ]
    return []


def check_sections(text: str) -> list[Problem]:
    found = sections(text)
    problems: list[Problem] = []
    names = [section.name for section in found]
    for section in found:
        if section.name not in SECTIONS:
            problems.append(
                Problem(
                    section.line,
                    "extra-section",
                    f"**{section.name}** is not a section of the template",
                    "move what it says into Why, What this closes or Rejected, or drop it",
                )
            )
    for name in SECTIONS:
        count = names.count(name)
        if count == 0:
            problems.append(
                Problem(
                    LineNumber(1),
                    "missing-section",
                    f"there is no **{name}** section",
                    f"add a paragraph starting with the bold label **{name}**",
                )
            )
        elif count > 1:
            second = [s for s in found if s.name == name][1]
            problems.append(
                Problem(
                    second.line,
                    "repeated-section",
                    f"**{name}** appears {count} times",
                    "keep one, and if the record holds two decisions, split it",
                )
            )
    known = [section for section in found if section.name in SECTIONS]
    expected = sorted(known, key=lambda section: SECTIONS.index(section.name))
    for actual, wanted in zip(known, expected, strict=True):
        if actual.name != wanted.name:
            problems.append(
                Problem(
                    actual.line,
                    "section-order",
                    f"**{actual.name}** comes where **{wanted.name}** belongs",
                    "order the sections " + ", ".join(SECTIONS),
                )
            )
            break
    return problems


def rejected_options(text: str) -> tuple[LineNumber | None, list[tuple[LineNumber, str]]]:
    """The Rejected section's line and its bullets, each joined with its continuation lines."""
    start = next((section.line for section in sections(text) if section.name == "Rejected"), None)
    if start is None:
        return None, []
    bullets: list[tuple[LineNumber, str]] = []
    for number, line in prose_lines(text):
        if number <= start:
            continue
        if SECTION_LABEL.match(line):
            break
        if line.startswith("- "):
            bullets.append((number, line))
        elif bullets and line.strip():
            bullets[-1] = (bullets[-1][0], bullets[-1][1] + " " + line.strip())
    return start, bullets


def check_rejected(text: str) -> list[Problem]:
    start, bullets = rejected_options(text)
    if start is None:
        return []  # check_sections reports the missing section
    if not bullets:
        return [
            Problem(
                start,
                "no-rejected-option",
                "Rejected lists no option",
                "list each option a competent person would have chosen, as a bullet;"
                " with none, there was no decision to record",
            )
        ]
    return [
        Problem(
            number,
            "rejection-without-reversal",
            "this rejected option does not say what would reverse its rejection",
            'add a sentence such as "This would change if …", or for a decision that follows'
            " from another, say reversing it means reversing that one",
        )
        for number, bullet in bullets
        if not REVERSAL.search(bullet)
    ]


def code_spans(text: str) -> list[CodeSpan]:
    return [
        CodeSpan(match.group(1).strip(), number)
        for number, line in prose_lines(text)
        for match in INLINE_CODE.finditer(line)
    ]


def repo_paths(git: Git) -> set[str]:
    output = git(["ls-files", "--cached", "--others", "--exclude-standard"])
    return {line for line in output.splitlines() if line}


def names_a_path(span: str, paths: set[str]) -> bool:
    candidate = span.removeprefix("./").rstrip("/")
    if not candidate or " " in candidate:
        return False
    if candidate in paths or any(path.startswith(candidate + "/") for path in paths):
        return True
    return "/" in candidate and any(path.endswith("/" + candidate) for path in paths)


def definition_pattern(name: str) -> str:
    """An extended regex for a line that defines `name`, for git grep, which has no `\\b`."""
    before, after = "(^|[^a-z0-9_])", "([^a-z0-9_]|$)"
    space = "[[:space:]]+"
    keywords = "def|class|function|fn|type|interface|struct|enum|trait|const|let|var"
    sql = f'create{space}(table|view|index|trigger){space}(if{space}not{space}exists{space})?"?'
    return "|".join(
        (
            f"{before}({keywords}){space}{name}{after}",
            f"^{name}[[:space:]]*=",
            f"{before}{sql}{name}{after}",
        )
    )


def defines_name(span: str, git: Git) -> bool:
    name = span.removesuffix("()")
    if not IDENTIFIER.fullmatch(name):
        return False
    try:
        # `submodule.recurse` in a user's config makes git grep refuse --untracked.
        output = git(
            [
                "grep",
                "--no-recurse-submodules",
                "--untracked",
                "-l",
                "-i",
                "-E",
                definition_pattern(name),
                "--",
                ".",
                ":(exclude)*.md",
            ]
        )
    except subprocess.CalledProcessError as error:
        if error.returncode == 1:  # git grep found nothing
            return False
        raise
    return bool(output.strip())


def check_code_names(text: str, git: Git) -> list[Problem]:
    paths = repo_paths(git)
    problems: list[Problem] = []
    for span in code_spans(text):
        if names_a_path(span.text, paths):
            problems.append(
                Problem(
                    span.line,
                    "names-a-path",
                    f"`{span.text}` is a path in the repo",
                    "say what the file does for the decision, since the decision holds when the file"
                    " moves or is renamed",
                )
            )
        elif defines_name(span.text, git):
            problems.append(
                Problem(
                    span.line,
                    "names-the-code",
                    f"`{span.text}` is a name the repo's code defines",
                    "say what it is for in the decision's terms, since the decision holds when the code"
                    " is renamed",
                )
            )
    return problems


def check(text: str, git: Git) -> list[Problem]:
    problems = check_title(text) + check_sections(text) + check_rejected(text)
    problems += check_code_names(text, git)
    return sorted(problems, key=lambda problem: problem.line)


def report(record: Path, problem: Problem) -> str:
    return f"{record}:{problem.line}: {problem.kind}: {problem.what}. Fix: {problem.fix}"


def git_in(repo: Path) -> Git:
    def run(args: list[str]) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
        ).stdout

    return run


def find_repo(record: Path) -> Path:
    output = subprocess.run(
        ["git", "-C", str(record.resolve().parent), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return Path(output.strip())


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("record", type=Path)
    parser.add_argument("--repo", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str]) -> ExitCode:
    args = parse_args(argv)
    try:
        text = args.record.read_text()
    except OSError as error:
        print(f"Could not read {args.record}: {error}", file=sys.stderr)
        return ExitCode(2)
    try:
        repo = args.repo or find_repo(args.record)
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        print(
            f"{args.record} is in no git repo ({error}); pass the repo it governs with --repo",
            file=sys.stderr,
        )
        return ExitCode(2)
    try:
        problems = check(text, git_in(repo))
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        print(f"git could not run in {repo}: {detail.strip()}", file=sys.stderr)
        return ExitCode(2)
    for problem in problems:
        print(report(args.record, problem))
    if problems:
        print(f"{len(problems)} to fix in {args.record}; {SENTINEL}")
        return ExitCode(1)
    print(f"{args.record}: every check passed")
    return ExitCode(0)


if __name__ == "__main__":
    try:
        code = main(sys.argv[1:])
    except Exception:
        # Exit 1 means a list of problems to fix, so a crash must not end with it.
        traceback.print_exc()
        print("The check crashed, so the record was not checked.", file=sys.stderr)
        sys.exit(2)
    sys.exit(code)
