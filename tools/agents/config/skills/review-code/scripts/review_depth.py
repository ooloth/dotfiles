#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Recommend how deep to review a change, from its diff, and print the signals behind it.

A one-line typo fix and a change to an auth check get the same full review today. This reads a
unified diff, as `git diff`, `git show` or `gh pr diff` print it, and recommends one of three
depths, each with the signals that decided it:

  quick     only docs or only tests, or a small change that touches no risky path
  standard  everything that is neither quick nor deep
  deep      a risky path, a new dependency, or a large change

Signals: lines added and removed, files by kind (code, test, docs, config, lockfile, generated,
binary), whether the change is docs-only or tests-only, risky paths (auth, migrations, CI, infra,
secrets, agent instructions), new dependencies in a manifest, and lockfile-only changes, which the
skill sends to its dependency-update step instead.

Every threshold and every risky-path pattern below is a guess until the tier definitions are
settled. They are module constants so a replay against past reviews can tune them.

The script reads only the diff. It never runs git or gh, so the caller chooses the scope, and a
diff from any repository works.

Usage:
  git diff main...HEAD | review_depth.py [--json]
  review_depth.py --diff-file PATH [--json]

Exit codes:
  0  a depth was recommended
  2  no depth could be recommended: the input was empty or held no file diff; stderr says why.
     Never read this as quick.
"""

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Literal, NoReturn

Depth = Literal["quick", "standard", "deep"]
Kind = Literal["code", "test", "docs", "config", "lockfile", "generated", "binary"]
Risk = Literal["auth", "migrations", "ci", "infra", "secrets", "agent-instructions"]

# --- Thresholds: guesses until the tier definitions are settled. ---
# Reviewed lines (added + removed, skipped files excluded) at or under which a change with no
# risky path and no new dependency is quick.
QUICK_MAX_LINES = 20
QUICK_MAX_FILES = 2
# Reviewed lines or files at or over which a change is deep, whatever else it touches.
DEEP_MIN_LINES = 400
DEEP_MIN_FILES = 15

# The depth each risky-path category raises a change to at least. Agent instructions are prose
# that changes behaviour, so a docs-only change to one is not quick.
RISK_FLOOR: dict[Risk, Depth] = {
    "auth": "deep",
    "migrations": "deep",
    "ci": "deep",
    "infra": "deep",
    "secrets": "deep",
    "agent-instructions": "standard",
}

# Each pattern is searched in the lowercased path. A guess: a name like `author.py` must not count
# as auth, so the auth words sit between separators. "session" is left out: in agent tooling it
# names a Claude session far more often than a login. A docs file raises only the
# agent-instructions risk, so a decision record named for a token is not an auth change.
_SEP = r"(?:^|[/_.\-])"
_END = r"(?:$|[/_.\-])"
RISK_PATTERNS: dict[Risk, list[str]] = {
    "auth": [
        rf"{_SEP}(?:auth|authn|authz|oauth|oidc|saml|sso|login|logout){_END}",
        rf"{_SEP}(?:permission|permissions|rbac|acl|acls|policy|policies|jwt|csrf){_END}",
        rf"{_SEP}(?:password|passwords|crypto|signing){_END}",
    ],
    "migrations": [
        r"(?:^|/)migrations?/",
        r"(?:^|/)alembic/",
        r"(?:^|/)db/migrate/",
        r"\.sql$",
        rf"{_SEP}schema\.(?:prisma|rb|sql|graphql)$",
    ],
    "ci": [
        r"(?:^|/)\.github/workflows/",
        r"(?:^|/)\.github/actions/",
        r"(?:^|/)\.gitlab-ci\.ya?ml$",
        r"(?:^|/)\.circleci/",
        r"(?:^|/)\.buildkite/",
        r"(?:^|/)jenkinsfile$",
        r"(?:^|/)codefresh\.ya?ml$",
        r"(?:^|/)\.pre-commit-config\.ya?ml$",
    ],
    "infra": [
        r"\.tf$",
        r"\.tfvars$",
        r"\.hcl$",
        r"(?:^|/)(?:terraform|infra|infrastructure|deploy|k8s|kubernetes|helm|charts)/",
        r"(?:^|/)dockerfile(?:\.[^/]*)?$",
        r"(?:^|/)docker-compose[^/]*\.ya?ml$",
        r"(?:^|/)compose\.ya?ml$",
        r"(?:^|/)spacelift/",
    ],
    "secrets": [
        r"(?:^|/)\.env(?:\.[^/]*)?$",
        rf"{_SEP}(?:secret|secrets|credential|credentials|token|tokens|apikey|api-key){_END}",
        r"\.(?:pem|key|p12|pfx|jks|keystore)$",
        r"(?:^|/)\.npmrc$",
        r"(?:^|/)\.pypirc$",
    ],
    "agent-instructions": [
        r"(?:^|/)(?:claude|agents|gemini)\.md$",
        r"(?:^|/)skill\.md$",
        r"(?:^|/)\.claude/",
        r"(?:^|/)\.cursor/rules/",
        r"(?:^|/)copilot-instructions\.md$",
    ],
}
# An example file names the keys, not their values.
SECRETS_EXEMPT = re.compile(r"\.(?:example|sample|template)$")

LOCKFILES = {
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    "uv.lock",
    "poetry.lock",
    "pdm.lock",
    "pipfile.lock",
    "cargo.lock",
    "go.sum",
    "gemfile.lock",
    "composer.lock",
    "brewfile.lock.json",
    "flake.lock",
}
GENERATED = [
    r"\.generated\.",
    r"_pb2(?:_grpc)?\.pyi?$",
    r"\.pb\.go$",
    r"(?:^|/)__snapshots__/",
    r"\.snap$",
    r"\.min\.(?:js|css)$",
    r"(?:^|/)(?:vendor|node_modules)/",
]
DOCS_SUFFIXES = {".md", ".mdx", ".rst", ".txt", ".adoc"}
CONFIG_SUFFIXES = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".plist", ".xml"}
TEST_PATTERNS = [
    r"(?:^|/)tests?/",
    r"(?:^|/)__tests__/",
    r"(?:^|/)spec/",
    r"(?:^|/)test_[^/]+$",
    r"_test\.[^/.]+$",
    r"\.(?:test|spec)\.[^/.]+$",
    r"(?:^|/)conftest\.py$",
]


def cannot_tell(message: str) -> NoReturn:
    print(f"review_depth: {message}", file=sys.stderr)
    raise SystemExit(2)


# --- Parsing the diff ---


@dataclass
class FileDiff:
    path: str
    old_path: str | None = None  # set for a rename
    status: Literal["added", "deleted", "modified", "renamed"] = "modified"
    binary: bool = False
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")


def _unquote(path: str) -> str:
    """Git quotes a path with unusual characters; strip the quotes, leave escapes as they are."""
    return path[1:-1] if len(path) >= 2 and path[0] == '"' and path[-1] == '"' else path


def _strip_prefix(path: str) -> str:
    path = _unquote(path.strip())
    return path[2:] if path[:2] in ("a/", "b/") else path


def _paths_from_header(line: str) -> tuple[str, str]:
    """The two paths on a `diff --git a/X b/Y` line. A path with ` b/` in it is ambiguous here,
    so the `---`, `+++` and rename lines that follow win when present."""
    rest = line[len("diff --git ") :]
    cut = rest.rfind(" b/")
    if cut == -1:
        parts = rest.split(" ", 1)
        return _strip_prefix(parts[0]), _strip_prefix(parts[-1])
    return _strip_prefix(rest[:cut]), _strip_prefix(rest[cut + 1 :])


def parse_diff(text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    current: FileDiff | None = None
    old_left = new_left = 0  # lines still to read in the current hunk
    # Split on newlines only: splitlines() also splits on form feeds and other separators that
    # a changed line can hold.
    for line in text.split("\n"):
        if current is not None and (old_left > 0 or new_left > 0):
            # Inside a hunk, every line is content, even one that looks like a header.
            if line.startswith("+"):
                current.added.append(line[1:])
                new_left -= 1
            elif line.startswith("-"):
                current.removed.append(line[1:])
                old_left -= 1
            elif line.startswith("\\"):
                pass  # "\ No newline at end of file"
            else:
                old_left -= 1
                new_left -= 1
            continue
        if line.startswith("diff --git "):
            old, new = _paths_from_header(line)
            current = FileDiff(path=new, old_path=old if old != new else None)
            files.append(current)
            continue
        if current is None:
            continue  # a commit header from `git show`, or anything before the first file
        if line.startswith("new file mode"):
            current.status = "added"
        elif line.startswith("deleted file mode"):
            current.status = "deleted"
        elif line.startswith("rename from "):
            current.old_path = _unquote(line[len("rename from ") :])
            current.status = "renamed"
        elif line.startswith("rename to "):
            current.path = _unquote(line[len("rename to ") :])
            current.status = "renamed"
        elif line.startswith("Binary files ") or line == "GIT binary patch":
            current.binary = True
        elif line.startswith("--- "):
            if line[4:].strip() != "/dev/null":
                current.old_path = _strip_prefix(line[4:])
        elif line.startswith("+++ "):
            if line[4:].strip() != "/dev/null":
                current.path = _strip_prefix(line[4:])
            elif current.old_path:
                current.path = current.old_path
        elif m := HUNK.match(line):
            old_left = int(m.group(1)) if m.group(1) is not None else 1
            new_left = int(m.group(2)) if m.group(2) is not None else 1
    for f in files:
        if f.old_path == f.path:
            f.old_path = None
    return files


# --- Classifying files ---


def kind_of(f: FileDiff) -> Kind:
    path = f.path.lower()
    name = PurePosixPath(path).name
    suffix = PurePosixPath(path).suffix
    if f.binary:
        return "binary"
    if name in LOCKFILES:
        return "lockfile"
    if any(re.search(p, path) for p in GENERATED):
        return "generated"
    if any(re.search(p, path) for p in TEST_PATTERNS):
        return "test"
    if suffix in DOCS_SUFFIXES or name in {"readme", "license", "changelog", "notice"}:
        return "docs"
    if suffix in CONFIG_SUFFIXES or name.startswith(".") or name in {"brewfile", "makefile"}:
        return "config"
    return "code"


def risks_of(f: FileDiff, kind: Kind) -> list[Risk]:
    paths = {f.path.lower()} | ({f.old_path.lower()} if f.old_path else set())
    found: list[Risk] = []
    for risk, patterns in RISK_PATTERNS.items():
        if kind == "docs" and risk != "agent-instructions":
            continue
        for path in paths:
            if risk == "secrets" and SECRETS_EXEMPT.search(path):
                continue
            if any(re.search(p, path) for p in patterns):
                found.append(risk)
                break
    return found


# --- New dependencies ---

_NPM_DEP = re.compile(r'^\s*"(@?[A-Za-z0-9._\-/]+)"\s*:\s*"[^"]*"\s*,?\s*$')
_NPM_NOT_DEPS = {
    "name",
    "version",
    "description",
    "main",
    "module",
    "types",
    "type",
    "license",
    "author",
    "homepage",
    "private",
    "packageManager",
    "node",
    "npm",
}
_PEP508 = re.compile(r'^\s*"([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]*\])?\s*(?:[<>=!~;@ ]|")')
_REQUIREMENT = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]*\])?\s*(?:[<>=!~;@]|$)")
_CARGO = re.compile(r"^\s*([A-Za-z0-9_\-]+)\s*=\s*(?:\"|\{)")
_GO = re.compile(r"^\s*(?:require\s+)?([a-z0-9.\-]+\.[a-z]{2,}/[^\s]+)\s+v\d")
_GEM = re.compile(r"""^\s*gem\s+['"]([^'"]+)['"]""")
_BREW = re.compile(r"""^\s*(?:brew|cask|tap|mas|vscode|uv|npm|cargo|go)\s+['"]([^'"]+)['"]""")
_SCRIPT_HEADER_DEP = re.compile(r'^#\s+"([A-Za-z0-9][A-Za-z0-9._\-]*)')


def _dep_names(path: str, lines: list[str]) -> set[str]:
    """Dependency names a manifest's lines name. A heuristic over diff lines, which lack the
    section each line sits in, so a matching line elsewhere in the manifest can count too."""
    name = PurePosixPath(path.lower()).name
    names: set[str] = set()
    for line in lines:
        m = None
        if name == "package.json":
            m = _NPM_DEP.match(line)
            if m and m.group(1) in _NPM_NOT_DEPS:
                m = None
        elif name == "pyproject.toml":
            m = _PEP508.match(line)
        elif re.fullmatch(r"requirements[^/]*\.(?:txt|in)", name):
            m = None if line.lstrip().startswith(("#", "-")) else _REQUIREMENT.match(line)
        elif name == "cargo.toml":
            m = _CARGO.match(line)
            if m and m.group(1) in {"name", "version", "edition", "authors", "license"}:
                m = None
        elif name == "go.mod":
            m = _GO.match(line)
        elif name == "gemfile":
            m = _GEM.match(line)
        elif name == "brewfile":
            m = _BREW.match(line)
        elif name.endswith(".py"):
            m = _SCRIPT_HEADER_DEP.match(line)
        if m:
            names.add(m.group(1).lower().replace("_", "-"))
    return names


def new_dependencies(f: FileDiff) -> list[str]:
    """Names an added line brings into a manifest that no removed line had, so a version bump,
    which removes and adds the same name, does not count."""
    if f.path.lower().endswith(".py") and not any(
        line.startswith("# dependencies") for line in f.added + f.removed
    ):
        # Only a uv inline header names dependencies in a .py file; its list starts here. A header
        # whose `dependencies = [` line is unchanged is missed: a known gap in this prototype.
        return []
    return sorted(_dep_names(f.path, f.added) - _dep_names(f.path, f.removed))


# --- Recommending a depth ---

_ORDER: dict[Depth, int] = {"quick": 0, "standard": 1, "deep": 2}


@dataclass
class FileSignal:
    path: str
    kind: Kind
    status: str
    added: int
    removed: int
    risks: list[Risk]
    new_dependencies: list[str]
    old_path: str | None = None


@dataclass
class Recommendation:
    depth: Depth
    reasons: list[str]
    files_reviewed: int
    files_skipped: int
    lines_added: int
    lines_removed: int
    kinds: dict[str, int]
    docs_only: bool
    tests_only: bool
    lockfile_only: bool
    risky_paths: dict[Risk, list[str]]
    new_dependencies: dict[str, list[str]]
    files: list[FileSignal]
    thresholds_are_guesses: bool = True


SKIPPED_KINDS: set[Kind] = {"lockfile", "generated", "binary"}


def _some(items: list[str], show: int = 3) -> str:
    """The first few items, and how many more, so a reason stays one line on a huge diff."""
    shown = ", ".join(items[:show])
    return shown if len(items) <= show else f"{shown} and {len(items) - show} more"


def recommend(diffs: list[FileDiff]) -> Recommendation:
    files: list[FileSignal] = []
    for f in diffs:
        kind = kind_of(f)
        files.append(
            FileSignal(
                path=f.path,
                old_path=f.old_path,
                kind=kind,
                status=f.status,
                added=len(f.added),
                removed=len(f.removed),
                risks=risks_of(f, kind),
                new_dependencies=new_dependencies(f),
            )
        )
    reviewed = [f for f in files if f.kind not in SKIPPED_KINDS]
    added = sum(f.added for f in reviewed)
    removed = sum(f.removed for f in reviewed)
    lines = added + removed
    kinds: dict[str, int] = {}
    for f in files:
        kinds[f.kind] = kinds.get(f.kind, 0) + 1
    risky: dict[Risk, list[str]] = {}
    for f in files:
        for r in f.risks:
            risky.setdefault(r, []).append(f.path)
    deps = {f.path: f.new_dependencies for f in files if f.new_dependencies}
    reviewed_kinds = {f.kind for f in reviewed}
    docs_only = reviewed_kinds == {"docs"}
    tests_only = reviewed_kinds == {"test"}
    lockfile_only = bool(files) and {f.kind for f in files} == {"lockfile"}

    depth: Depth = "standard"
    reasons: list[str] = []

    def raise_to(target: Depth, reason: str) -> None:
        nonlocal depth
        if _ORDER[target] > _ORDER[depth]:
            depth = target
        reasons.append(f"{target}: {reason}")

    if lockfile_only:
        reasons.append(
            "lockfile-only: take the skill's dependency-update step, which checks each release"
        )
    small = lines <= QUICK_MAX_LINES and len(reviewed) <= QUICK_MAX_FILES
    if docs_only or tests_only or small:
        depth = "quick"
        if docs_only:
            reasons.append("quick: only docs changed")
        elif tests_only:
            reasons.append("quick: only tests changed")
        else:
            reasons.append(
                f"quick: {lines} lines in {len(reviewed)} file(s), at or under "
                f"{QUICK_MAX_LINES} lines and {QUICK_MAX_FILES} files"
            )
    for risk, paths in risky.items():
        raise_to(RISK_FLOOR[risk], f"risky path ({risk}): {_some(paths)}")
    if deps:
        names = sorted({n for ns in deps.values() for n in ns})
        raise_to("deep", f"new dependency in {_some(list(deps))}: {_some(names)}")
    if lines >= DEEP_MIN_LINES:
        raise_to("deep", f"{lines} lines changed, at or over {DEEP_MIN_LINES}")
    if len(reviewed) >= DEEP_MIN_FILES:
        raise_to("deep", f"{len(reviewed)} files changed, at or over {DEEP_MIN_FILES}")
    if depth == "standard" and not any(r.startswith("standard") for r in reasons):
        reasons.append("standard: neither quick nor deep")

    return Recommendation(
        depth=depth,
        reasons=reasons,
        files_reviewed=len(reviewed),
        files_skipped=len(files) - len(reviewed),
        lines_added=added,
        lines_removed=removed,
        kinds=dict(sorted(kinds.items())),
        docs_only=docs_only,
        tests_only=tests_only,
        lockfile_only=lockfile_only,
        risky_paths=risky,
        new_dependencies=deps,
        files=files,
    )


def render(rec: Recommendation) -> str:
    out = [f"Depth: {rec.depth}", "", "Why:"]
    out += [f"  - {r}" for r in rec.reasons]
    out += [
        "",
        "Signals:",
        f"  files: {rec.files_reviewed} reviewed, {rec.files_skipped} skipped"
        " (lockfile, generated or binary)",
        f"  lines: +{rec.lines_added} -{rec.lines_removed} in reviewed files",
        "  kinds: " + ", ".join(f"{k} {n}" for k, n in rec.kinds.items()),
        f"  docs only: {'yes' if rec.docs_only else 'no'}",
        f"  tests only: {'yes' if rec.tests_only else 'no'}",
        f"  lockfile only: {'yes' if rec.lockfile_only else 'no'}",
        "  risky paths:" + (" none" if not rec.risky_paths else ""),
    ]
    for risk, paths in rec.risky_paths.items():
        out += [f"    {risk}: {p}" for p in paths]
    out.append("  new dependencies:" + (" none" if not rec.new_dependencies else ""))
    for path, names in rec.new_dependencies.items():
        out.append(f"    {path}: {', '.join(names)}")
    out += ["", "Every threshold and pattern is a guess until the tier definitions settle."]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--diff-file", type=Path, help="read the diff from here, not stdin")
    parser.add_argument("--json", action="store_true", help="print the recommendation as JSON")
    args = parser.parse_args(argv)
    if args.diff_file:
        try:
            text = args.diff_file.read_text(errors="replace")
        except OSError as e:
            cannot_tell(f"could not read {args.diff_file}: {e.strerror}")
    else:
        if sys.stdin.isatty():
            cannot_tell("no diff on stdin; pipe one in or pass --diff-file.")
        text = sys.stdin.buffer.read().decode(errors="replace")
    if not text.strip():
        cannot_tell("the diff is empty, so there is nothing to review.")
    diffs = parse_diff(text)
    if not diffs:
        cannot_tell("the input holds no `diff --git` section; pass a git-format unified diff.")
    rec = recommend(diffs)
    print(json.dumps(asdict(rec), indent=2) if args.json else render(rec))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
