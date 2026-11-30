#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Say whether anything in the repo could read the files a commit changes.

The commit skill runs this before step 2. Exit 0 means every path is a Markdown file and nothing
outside Markdown could see the change, so the full test suite may be skipped. For a file edited in
place, which is at HEAD, in the index and on disk, only a string naming a file of that name counts.
For a file added, deleted or renamed, a string naming a directory above it counts too, and so does
anything that reads Markdown files by extension or by a name built from a variable, because code
that only lists names sees a file appear or vanish. Exit 1 means something might read a path, and
the full suite runs as usual. Exit 2 means the check could not run, or a path is outside the
repository or exists neither at HEAD nor on disk, which is never a reason to skip anything.

For an edit in place, a test that reads the file's content without naming it is not counted: one
that walks a folder, globs Markdown files, or builds the name from a variable. Nor is a name built
at run time some other way, for any change. That is why CI still runs every test once the commit is
pushed.

A comment that cites a file by bare name ("per CLAUDE.md") is not a read. A file name in quotes
is, because that is how code opens a file.

Usage:
  check_unread.py <path>...      paths as given to `git commit -- <path>...`
"""

import re
import subprocess
import sys
from enum import Enum
from pathlib import Path

# Lockfiles and other Markdown are never readers. `-I` skips binaries.
EXCLUDE = [
    ":(exclude)*.md",
    ":(exclude)*.lock",
    ":(exclude)package-lock.json",
    ":(exclude)pnpm-lock.yaml",
]

# Patterns that read Markdown files whatever their name: globs, extension tests, regexes, and names
# built from a variable, such as f"{name}.md".
EVERY_MARKDOWN = [r"\*\.md", r"[\"']\.md[\"']", r"[})]\.md[\"']", r"\\\.md", r"\.md\$"]


class Change(Enum):
    """How a commit changes a path, which decides what could see the change."""

    EDITED_IN_PLACE = "edited in place: only references to the file itself count"
    ADDED_OR_REMOVED = "added or removed: folder and Markdown readers count too"


def git(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def grep(root: Path, flag: str, patterns: list[str]) -> list[str]:
    """Lines in tracked files outside Markdown that match any pattern.

    Untracked files are left out: they are not in the commit, and CI never sees them.
    """
    args = ["grep", "-n", "-I", flag]
    for pattern in patterns:
        args += ["-e", pattern]
    result = git(*args, "--", ".", *EXCLUDE, cwd=root)
    if result.returncode == 1:
        return []
    if result.returncode != 0:
        raise RuntimeError(f"git grep failed: {result.stderr.strip()}")
    return result.stdout.splitlines()


def quoted(root: Path, name: str) -> list[str]:
    """Lines that hold `name`, optionally after a path prefix or before a slash, inside quotes."""
    pattern = re.compile(r"""(["'])(?:[^"'\n]*/)?\.?/?""" + re.escape(name) + r"/?\1")
    return [line for line in grep(root, "-F", [name]) if pattern.search(line.split(":", 2)[-1])]


def classify(root: Path, path: str) -> Change | None:
    """Edited in place when the path is at HEAD, in the index and on disk; None when it is nowhere."""
    at_head = git("cat-file", "-e", f"HEAD:{path}", cwd=root).returncode == 0
    in_index = git("ls-files", "--error-unmatch", "--", path, cwd=root).returncode == 0
    on_disk = (root / path).is_symlink() or (root / path).exists()
    if at_head and in_index and on_disk:
        return Change.EDITED_IN_PLACE
    if at_head or on_disk:
        return Change.ADDED_OR_REMOVED
    return None


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: check_unread.py <path>...", file=sys.stderr)
        return 2
    top = git("rev-parse", "--show-toplevel", cwd=Path.cwd())
    if top.returncode != 0:
        print(f"not in a git repository: {top.stderr.strip()}", file=sys.stderr)
        return 2
    root = Path(top.stdout.strip())
    paths: list[str] = []
    for arg in argv:
        # Resolve the folders but not the final name, so a symlink is checked under its own name.
        given = Path.cwd() / arg
        try:
            path = (given.parent.resolve() / given.name).relative_to(root.resolve()).as_posix()
        except ValueError:
            print(f"{arg} is outside the repository at {root}", file=sys.stderr)
            return 2
        if path not in paths:
            paths.append(path)

    changes: dict[str, Change] = {}
    for path in paths:
        change = classify(root, path)
        if change is None:
            print(f"{path} exists neither at HEAD nor on disk", file=sys.stderr)
            return 2
        changes[path] = change

    reasons: list[str] = []
    for path in paths:
        if not path.endswith(".md"):
            reasons.append(f"{path}: not a Markdown file")
    try:
        for path, change in changes.items():
            for line in quoted(root, Path(path).name):
                reasons.append(
                    f"{path}: a string names a file called {Path(path).name}: {line[:160]}"
                )
            match change:
                case Change.EDITED_IN_PLACE:
                    pass
                case Change.ADDED_OR_REMOVED:
                    for parent in Path(path).parents:
                        if parent.as_posix() != ".":
                            for line in quoted(root, parent.as_posix()):
                                reasons.append(
                                    f"{path}'s directory is named in a string: {line[:160]}"
                                )
        if Change.ADDED_OR_REMOVED in changes.values():
            for line in grep(root, "-E", EVERY_MARKDOWN):
                reasons.append(f"something reads every Markdown file: {line[:160]}")
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 2

    if reasons:
        print("Run the full test suite. Something might read these paths:")
        print("\n".join(f"- {reason}" for reason in reasons))
        return 1
    for path, change in changes.items():
        print(f"{path}: {change.value}")
    print(
        f"No reader that counts was found for {', '.join(paths)}. The full test suite may be skipped."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
