#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["hypothesis"]
# ///
"""Tests for tools/claude/cc.bash, which starts Claude Code in a permission mode, after the work
logins on the work laptop, told where a repo's related repos are, and held on Vertex AI in a repo
PRIVATE_VERTEX_ONLY_REPOS lists or when passed --vertex, refusing to start where that could fail.

Run with: uv run tools/claude/tests/test_cc.py

Each test builds a throwaway HOME holding the repo at ~/Repos/ooloth/dotfiles, the install path in
utils.bash, and runs the script from the folder the test names, under macOS's own bash except
where a test names another. A `claude` stub on PATH records its arguments separated by NUL bytes,
with the text of an --append-system-prompt-file in place of its path, so no test reaches the real
Claude Code.
The tests of the map's handling in general source the real cc.bash and replace only its
`related_repos` lookup before calling `main`.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

REPO = Path(__file__).resolve().parent.parent.parent.parent
SCRIPT = "tools/claude/cc.bash"

# cc.bash passes --append-system-prompt-file a /dev/fd path to a pipe it opened. That path names a
# descriptor of whichever process opens it, so only the stub can read it, and it records the text
# in the path's place
CLAUDE_STUB = """#!/bin/bash
previous=""
for arg in "$@"; do
  if [[ "$previous" == --append-system-prompt-file ]]; then
    printf '%s\\0' "$(cat "$arg")"
  else
    printf '%s\\0' "$arg"
  fi
  previous="$arg"
done > "${CLAUDE_LOG}"
printf '%s\\n' "${ANTHROPIC_VERTEX_PROJECT_ID-<unset>}" "${CLOUD_ML_REGION-<unset>}" > "${CLAUDE_LOG}.env"
printf 'claude\\n' >> "${CLAUDE_LOG}.order"
"""

# Stands in for osascript, which posts a macOS notification, recording the text it would show
OSASCRIPT_STUB = """#!/bin/bash
printf '%s\\n' "${@: -1}" >> "${CLAUDE_LOG}.notified"
"""

# Stands in for `uv run ... auth.py`, the work logins, recording that it ran and in what order
UV_STUB = """#!/bin/bash
printf 'uv %s\\n' "$*" >> "${CLAUDE_LOG}.order"
exit "${UV_EXIT:-0}"
"""


@dataclass(frozen=True)
class Run:
    status: int
    output: str
    claude: list[str] | None


def write_stubs(folder: Path) -> Path:
    """Write the `claude` stub, the `uv` stub that stands in for auth.py, and the `osascript` stub
    that records notifications, into `folder`, then make the folder read-only, so examples that share
    it can't change what the others run."""
    folder.mkdir(parents=True, exist_ok=True)
    claude = folder / "claude"
    claude.write_text(CLAUDE_STUB)
    claude.chmod(0o755)
    uv = folder / "uv"
    uv.write_text(UV_STUB)
    uv.chmod(0o755)
    osascript = folder / "osascript"
    osascript.write_text(OSASCRIPT_STUB)
    osascript.chmod(0o755)
    folder.chmod(0o555)
    return folder


class Machine:
    """A temporary HOME and a folder of sibling repos for cc.bash to run in.

    `stubs` is a folder from write_stubs to share between Machines. A newly written executable is
    slow to start the first time on a Mac running endpoint security, so a property test that builds
    a Machine per example shares one folder rather than writing the stub again each time.
    """

    def __init__(self, root: Path, stubs: Path | None = None) -> None:
        root = root.resolve()
        self.home = root / "home"
        dotfiles = self.home / "Repos" / "ooloth" / "dotfiles"
        dotfiles.parent.mkdir(parents=True)
        dotfiles.symlink_to(REPO)
        self.repos = root / "repos"
        self.app = self.repos / "app"
        self.app.mkdir(parents=True)
        self.stubs = stubs or write_stubs(root / "stubs")
        self._claude_log = root / "claude.log"
        # Further variables every run gets, such as the private values a machine's private.env sets
        self.extra_env: dict[str, str] = {}
        # Variables every run leaves unset, overriding the defaults and extra_env
        self.unset: set[str] = set()

    def sibling(self, name: str) -> Path:
        folder = self.repos / name
        folder.mkdir()
        return folder

    def make_git_repo(self, folder: Path) -> None:
        """Turn `folder` into a git repo with one commit, so a worktree can be added to it."""
        git = [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.com",
            "-C",
            str(folder),
        ]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)

    def make_repo_with_origin(self, folder: Path, url: str) -> None:
        """Turn `folder` into a git repo with one commit whose origin remote is `url`."""
        folder.mkdir(parents=True, exist_ok=True)
        self.make_git_repo(folder)
        subprocess.run(["git", "-C", str(folder), "remote", "add", "origin", url], check=True)

    def make_bare_clone_worktree(self, url: str) -> Path:
        """A worktree of a bare clone whose origin is `url`, laid out as hub lays out its PR
        worktrees: ~/.hub/repos/<name>/pr-1, inside the bare repo."""
        source = self.repos / "source-for-bare"
        source.mkdir()
        self.make_git_repo(source)
        bare = self.repos / "hub-repos" / "app"
        bare.parent.mkdir(parents=True)
        subprocess.run(["git", "clone", "-q", "--bare", str(source), str(bare)], check=True)
        subprocess.run(["git", "-C", str(bare), "remote", "set-url", "origin", url], check=True)
        worktree = bare / "pr-1"
        subprocess.run(
            ["git", "-C", str(bare), "worktree", "add", "-q", "-b", "pr-1", str(worktree)],
            check=True,
        )
        return worktree

    def notified(self) -> list[str]:
        """The notifications the last run posted, one text a line."""
        log = Path(f"{self._claude_log}.notified")
        return log.read_text().splitlines() if log.exists() else []

    def add_worktree(self, repo: Path, folder: Path) -> None:
        folder.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "-C", str(repo), "worktree", "add", "-q", "-b", folder.name, str(folder)],
            check=True,
        )

    def _env(self, computer: str, related: str | None) -> dict[str, str]:
        # A PRIVATE_* variable is always set, even when empty, so cc.bash keeps what it inherited
        # rather than reading the repo's private.env. None leaves PRIVATE_RELATED_REPOS unset.
        private = (
            {"PRIVATE_UNRELATED": ""} if related is None else {"PRIVATE_RELATED_REPOS": related}
        )
        env = {
            "HOME": str(self.home),
            "PATH": f"{self.stubs}:/usr/bin:/bin:/usr/sbin:/sbin",
            "CLAUDE_LOG": str(self._claude_log),
            "COMPUTER": computer,
            "PRIVATE_VERTEX_ONLY_REPOS": "",
            **private,
            **self.extra_env,
        }
        return {key: value for key, value in env.items() if key not in self.unset}

    def started(self) -> list[str]:
        """What the last run started, in order: `claude`, and `uv` lines for the work logins."""
        order = Path(f"{self._claude_log}.order")
        return order.read_text().splitlines() if order.exists() else []

    def _run(
        self, command: list[str], computer: str, cwd: Path | None, related: str | None = ""
    ) -> Run:
        self._claude_log.unlink(missing_ok=True)
        Path(f"{self._claude_log}.order").unlink(missing_ok=True)
        Path(f"{self._claude_log}.notified").unlink(missing_ok=True)
        result = subprocess.run(
            command,
            cwd=cwd or self.app,
            env=self._env(computer, related),
            capture_output=True,
            text=True,
            check=False,
        )
        claude = (
            # Bytes, because reading text would turn each \r into \n
            self._claude_log.read_bytes().decode().split("\0")[:-1]
            if self._claude_log.exists()
            else None
        )
        return Run(result.returncode, result.stdout + result.stderr, claude)

    def vertex_settings(self) -> tuple[str, str]:
        """The Vertex AI project and region the last run's `claude` was started with."""
        project, region = Path(f"{self._claude_log}.env").read_text().splitlines()
        return project, region

    def run(
        self, *args: str, computer: str = "air", cwd: Path | None = None, related: str | None = ""
    ) -> Run:
        """Run the shipped cc.bash, as `cc` does, with PRIVATE_RELATED_REPOS set to
        `related`, or unset when it is None."""
        return self._run(["/bin/bash", str(REPO / SCRIPT), *args], computer, cwd, related)

    def run_with_map(
        self,
        related: list[str],
        *args: str,
        computer: str = "air",
        cwd: Path | None = None,
        bash: str = "/bin/bash",
    ) -> Run:
        """Run the shipped cc.bash under `bash` with its lookup replaced by one that lists
        `related`."""
        lines = "".join(f"printf '%s\\n' {r!r}; " for r in related)
        program = f'source "$1"; related_repos() {{ {lines}:; }}; shift; main "$@"'
        command = [bash, "-c", program, "_", str(REPO / SCRIPT), *args]
        return self._run(command, computer, cwd)


class UnmappedFolder(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_a_personal_mac_passes_its_mode_then_the_callers_arguments(self) -> None:
        run = self.machine.run("--continue")

        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.claude, ["--permission-mode", "bypassPermissions", "--continue"])
        self.assertEqual(run.output, "")

    def test_work_laptop_starts_in_auto_mode(self) -> None:
        run = self.machine.run(computer="work")

        self.assertEqual(run.claude, ["--permission-mode", "auto"], run.output)

    def test_personal_macs_start_with_permissions_bypassed(self) -> None:
        for computer in ("air", "mini"):
            with self.subTest(computer=computer):
                run = self.machine.run(computer=computer)

                self.assertEqual(run.claude, ["--permission-mode", "bypassPermissions"], run.output)


class WorkLogins(unittest.TestCase):
    """A work session someone is watching runs the work logins first, so an expired one opens in
    the browser before the session needs it. One nobody watches skips them rather than wait."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_a_work_session_runs_the_logins_before_claude(self) -> None:
        run = self.machine.run(computer="work")

        self.assertEqual(run.status, 0, run.output)
        [logins, claude] = self.machine.started()
        self.assertRegex(logins, r"^uv run --offline .*/features/auth/auth\.py$")
        self.assertEqual(claude, "claude")

    def test_the_session_starts_when_a_login_stays_expired(self) -> None:
        self.machine.extra_env["UV_EXIT"] = "1"

        run = self.machine.run(computer="work")

        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(self.machine.started()[-1], "claude")

    def test_an_unattended_work_session_skips_them(self) -> None:
        run = self.machine.run("--unattended", "/review x", computer="work")

        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(self.machine.started(), ["claude"])

    def test_a_personal_mac_skips_them(self) -> None:
        run = self.machine.run(computer="air")

        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(self.machine.started(), ["claude"])


class VertexProject(unittest.TestCase):
    """Every work session can use Vertex AI, so a switch in the settings file moves it there."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))
        self.machine.extra_env["PRIVATE_VERTEX_PROJECT"] = "example-vertex-1234"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_a_work_session_gets_the_project_and_region(self) -> None:
        run = self.machine.run(computer="work")

        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(self.machine.vertex_settings(), ("example-vertex-1234", "global"))

    def test_a_personal_mac_session_gets_neither(self) -> None:
        run = self.machine.run(computer="air")

        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(self.machine.vertex_settings(), ("<unset>", "<unset>"))


class Unattended(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_starts_in_auto_mode_on_every_machine(self) -> None:
        for computer in ("air", "mini", "work"):
            with self.subTest(computer=computer):
                run = self.machine.run("--unattended", "/review x", computer=computer)

                self.assertEqual(run.status, 0, run.output)
                self.assertEqual(run.claude, ["--permission-mode", "auto", "/review x"])

    def test_the_option_never_reaches_claude(self) -> None:
        run = self.machine.run("--unattended", "/review x")

        assert run.claude is not None
        self.assertNotIn("--unattended", run.claude)

    def test_without_the_option_nothing_changes(self) -> None:
        run = self.machine.run("/review x")

        self.assertEqual(run.claude, ["--permission-mode", "bypassPermissions", "/review x"])


class CallersMode(unittest.TestCase):
    """A caller such as hub, whose sessions read text other people wrote, chooses the mode."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_reaches_claude_with_no_mode_of_cc_bashs_beside_it(self) -> None:
        for computer in ("air", "mini", "work"):
            for mode in (["--permission-mode", "auto"], ["--permission-mode=auto"]):
                with self.subTest(computer=computer, mode=mode):
                    run = self.machine.run(*mode, "review this", computer=computer)

                    self.assertEqual(run.status, 0, run.output)
                    self.assertEqual(run.claude, [*mode, "review this"])

    def test_on_the_work_laptop_the_logins_still_run_before_claude(self) -> None:
        # hub's own launch: its mode, and someone may be watching the tab
        for mode in (["--permission-mode", "auto"], ["--permission-mode=auto"]):
            with self.subTest(mode=mode):
                self.machine = Machine(Path(tempfile.mkdtemp(dir=self._tmp.name)))
                run = self.machine.run(*mode, "review this", computer="work")

                self.assertEqual(run.status, 0, run.output)
                [logins, claude] = self.machine.started()
                self.assertRegex(logins, r"^uv run --offline .*/features/auth/auth\.py$")
                self.assertEqual(claude, "claude")

    def test_a_mode_after_a_double_dash_is_the_prompt_not_a_mode(self) -> None:
        run = self.machine.run("--", "--permission-mode")

        self.assertEqual(
            run.claude, ["--permission-mode", "bypassPermissions", "--", "--permission-mode"]
        )

    def test_with_unattended_it_stops_before_starting_anything(self) -> None:
        run = self.machine.run("--unattended", "--permission-mode", "auto", computer="work")

        self.assertEqual(run.status, 2, run.output)
        self.assertIn("--unattended", run.output)
        self.assertIsNone(run.claude)
        self.assertEqual(self.machine.started(), [])


# Every bash on this machine, since `cc` runs cc.bash under the bash on PATH while the other tests
# use macOS's bash 3.2, and the two keep a process substitution open for different lengths of time
BASHES = sorted({"/bin/bash", *filter(None, [shutil.which("bash")])})


class CallersSystemPrompt(unittest.TestCase):
    def test_reaches_claude_beside_the_related_repo_hints_under_every_bash(self) -> None:
        for bash in BASHES:
            with self.subTest(bash=bash), tempfile.TemporaryDirectory() as tmp:
                machine = Machine(Path(tmp))
                infra = machine.sibling("infra")

                run = machine.run_with_map(
                    ["infra"], "--append-system-prompt", "hub's guidance", bash=bash
                )

                self.assertEqual(
                    run.claude,
                    [
                        "--permission-mode",
                        "bypassPermissions",
                        "--append-system-prompt-file",
                        hint("infra", infra),
                        "--append-system-prompt",
                        "hub's guidance",
                    ],
                    run.output,
                )


class CallersSystemPromptFile(unittest.TestCase):
    """A caller's own --append-system-prompt-file, such as a worker's rules, would replace the
    hints' file, since Claude Code keeps only the last one, so cc.bash reads it into the same
    file."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))
        self.rules = Path(self._tmp.name) / "rules.md"
        self.rules.write_text("Report with SendMessage.")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_reaches_claude_in_one_file_with_the_hints_under_every_bash(self) -> None:
        infra = self.machine.sibling("infra")
        for bash in BASHES:
            with self.subTest(bash=bash):
                run = self.machine.run_with_map(
                    ["infra"], "--append-system-prompt-file", str(self.rules), "go", bash=bash
                )
                self.assertEqual(
                    run.claude,
                    [
                        "--permission-mode",
                        "bypassPermissions",
                        "--append-system-prompt-file",
                        f"Report with SendMessage.\n\n{hint('infra', infra)}",
                        "go",
                    ],
                    run.output,
                )

    def test_the_equals_form_is_read_into_the_same_file(self) -> None:
        infra = self.machine.sibling("infra")
        run = self.machine.run_with_map(["infra"], f"--append-system-prompt-file={self.rules}")
        self.assertEqual(
            run.claude,
            [
                "--permission-mode",
                "bypassPermissions",
                "--append-system-prompt-file",
                f"Report with SendMessage.\n\n{hint('infra', infra)}",
            ],
            run.output,
        )

    def test_one_after_a_double_dash_is_left_alone(self) -> None:
        infra = self.machine.sibling("infra")
        run = self.machine.run_with_map(
            ["infra"], "--", "--append-system-prompt-file", str(self.rules)
        )
        self.assertEqual(
            run.claude,
            [
                "--permission-mode",
                "bypassPermissions",
                "--append-system-prompt-file",
                hint("infra", infra),
                "--",
                "--append-system-prompt-file",
                "Report with SendMessage.",
            ],
            run.output,
        )

    def test_without_hints_it_reaches_claude_unchanged(self) -> None:
        run = self.machine.run_with_map([], "--append-system-prompt-file", str(self.rules), "go")
        self.assertEqual(
            run.claude,
            [
                "--permission-mode",
                "bypassPermissions",
                "--append-system-prompt-file",
                "Report with SendMessage.",
                "go",
            ],
            run.output,
        )

    def test_one_that_cannot_be_read_stops_the_session(self) -> None:
        self.machine.sibling("infra")
        missing = Path(self._tmp.name) / "missing.md"
        run = self.machine.run_with_map(["infra"], "--append-system-prompt-file", str(missing))
        self.assertNotEqual(run.status, 0)
        self.assertIn(str(missing), run.output)
        self.assertIsNone(run.claude)


class MappedFolder(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_names_each_related_repo_in_order_before_the_users_arguments(self) -> None:
        infra = self.machine.sibling("infra")
        docs = self.machine.sibling("docs")

        run = self.machine.run_with_map(["infra", "docs"], "--continue")

        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(
            run.claude,
            [
                "--permission-mode",
                "bypassPermissions",
                "--append-system-prompt-file",
                f"{hint('infra', infra)}\n{hint('docs', docs)}",
                "--continue",
            ],
        )

    def test_says_a_related_repo_is_not_cloned_where_it_was_looked_for(self) -> None:
        docs = self.machine.sibling("docs")

        run = self.machine.run_with_map(["infra", "docs"])

        self.assertEqual(run.status, 0, run.output)
        infra = self.machine.repos / "infra"
        self.assertEqual(
            run.claude,
            [
                "--permission-mode",
                "bypassPermissions",
                "--append-system-prompt-file",
                f"Related repo: `infra` is not cloned at `{infra}`.\n{hint('docs', docs)}",
            ],
        )

    def test_a_worktree_finds_related_repos_beside_its_main_checkout(self) -> None:
        infra = self.machine.sibling("infra")
        self.machine.make_git_repo(self.machine.app)
        worktree = self.machine.repos / "app-worktrees" / "feature"
        self.machine.add_worktree(self.machine.app, worktree)

        run = self.machine.run_with_map(["infra"], cwd=worktree)

        self.assertEqual(
            run.claude,
            [
                "--permission-mode",
                "bypassPermissions",
                "--append-system-prompt-file",
                hint("infra", infra),
            ],
            run.output,
        )


def hint(name: str, path: Path) -> str:
    """The system prompt line that tells a session about one related repo."""
    return (
        f"Related repo: `{name}` at `{path}`. It is a working checkout that may be on a feature"
        " branch or behind origin. To read origin's current default branch, run"
        " `git -C <path> fetch origin` and then `git -C <path> show origin/HEAD:<file>`. Don't"
        " change its branch or files; to change that repo, add a worktree beside it."
    )


class RelatedReposFromPrivateEnv(unittest.TestCase):
    """PRIVATE_RELATED_REPOS pairs a folder prefix with the repo a session there is told about."""

    PAIRS = "example-app=example-infra example-infra=example-app"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))
        self.app_repo = self.machine.sibling("example-app")
        self.infra_repo = self.machine.sibling("example-infra")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_on_the_work_laptop_each_checkout_worktree_and_clone_names_its_related_repo(
        self,
    ) -> None:
        cases = {
            "example-app": ("example-infra", self.infra_repo),
            "example-app-ticket-186": ("example-infra", self.infra_repo),
            "example-infra": ("example-app", self.app_repo),
            "example-infra-ticket-295": ("example-app", self.app_repo),
        }
        for folder_name, (name, path) in cases.items():
            with self.subTest(folder=folder_name):
                folder = self.machine.repos / folder_name
                folder.mkdir(exist_ok=True)

                run = self.machine.run(computer="work", cwd=folder, related=self.PAIRS)

                self.assertEqual(
                    run.claude,
                    ["--permission-mode", "auto", "--append-system-prompt-file", hint(name, path)],
                    run.output,
                )

    def test_a_personal_mac_names_nothing_even_with_pairs_set(self) -> None:
        run = self.machine.run(computer="air", cwd=self.infra_repo, related=self.PAIRS)

        self.assertEqual(run.claude, ["--permission-mode", "bypassPermissions"], run.output)

    def test_on_the_work_laptop_an_unset_key_is_named_and_claude_still_starts(self) -> None:
        run = self.machine.run(computer="work", cwd=self.infra_repo, related=None)

        self.assertEqual(run.claude, ["--permission-mode", "auto"], run.output)
        self.assertIn("PRIVATE_RELATED_REPOS is unset", run.output)

    def test_a_folder_no_prefix_matches_names_nothing(self) -> None:
        run = self.machine.run(computer="work", related=self.PAIRS)

        self.assertEqual(run.claude, ["--permission-mode", "auto"], run.output)

    def test_with_an_empty_key_a_session_names_nothing_and_prints_nothing(self) -> None:
        run = self.machine.run(computer="work", cwd=self.infra_repo)

        self.assertEqual(run.claude, ["--permission-mode", "auto"], run.output)
        self.assertEqual(run.output, "")


# The setting that keeps a session on Vertex AI whatever the switch in the user settings file says.
# It is written as --settings=<json>, so it can't take the caller's arguments as its own.
ON_VERTEX = '--settings={"env":{"CLAUDE_CODE_USE_VERTEX":"1"}}'
LISTED = "example-org/example-app"
LISTED_URL = "git@github.com:example-org/example-app.git"


class VertexOnlyRepos(unittest.TestCase):
    """PRIVATE_VERTEX_ONLY_REPOS names the owner/name repos whose sessions always use Vertex AI."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))
        self.machine.extra_env["PRIVATE_VERTEX_PROJECT"] = "example-vertex-1234"
        self.machine.extra_env["PRIVATE_VERTEX_ONLY_REPOS"] = f"example-org/other {LISTED}"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def assert_refused(self, run: Run, says: str) -> None:
        self.assertEqual(run.status, 2, run.output)
        self.assertIsNone(run.claude, run.output)
        self.assertEqual(self.machine.started(), [], "nothing starts, not even the logins")
        self.assertIn(says, run.output)
        self.assertEqual(len(self.machine.notified()), 1, run.output)
        self.assertIn(says, self.machine.notified()[0])

    def test_on_the_work_laptop_every_checkout_of_a_listed_repo_starts_on_vertex(self) -> None:
        checkout = self.machine.repos / "example-app"
        self.machine.make_repo_with_origin(checkout, LISTED_URL)
        worktree = self.machine.repos / "example-app-ticket-1"
        self.machine.add_worktree(checkout, worktree)
        renamed_clone = self.machine.repos / "some-other-name"
        self.machine.make_repo_with_origin(renamed_clone, LISTED_URL)
        hub_worktree = self.machine.make_bare_clone_worktree(LISTED_URL)
        for label, folder in {
            "checkout": checkout,
            "worktree": worktree,
            "clone in a differently named folder": renamed_clone,
            "worktree of a bare clone": hub_worktree,
        }.items():
            with self.subTest(label):
                run = self.machine.run("review this", computer="work", cwd=folder)

                self.assertEqual(
                    run.claude, ["--permission-mode", "auto", ON_VERTEX, "review this"], run.output
                )

    def test_a_listed_repo_matches_whatever_form_or_case_its_origin_url_takes(self) -> None:
        urls = [
            "git@github.com:example-org/example-app.git",
            "git@github.com:example-org/example-app",
            "ssh://git@github.com/example-org/example-app.git",
            "https://github.com/example-org/example-app.git",
            "https://github.com/example-org/example-app",
            "https://github.com/example-org/example-app/",
            "https://github.com/Example-Org/Example-App.git",
        ]
        for index, url in enumerate(urls):
            with self.subTest(url):
                folder = self.machine.repos / f"clone-{index}"
                self.machine.make_repo_with_origin(folder, url)

                run = self.machine.run(computer="work", cwd=folder)

                self.assertEqual(run.claude, ["--permission-mode", "auto", ON_VERTEX], run.output)

    def test_a_listed_repo_matches_through_an_insteadof_rewrite(self) -> None:
        folder = self.machine.repos / "example-app"
        # The owner appears only once git applies the rewrite
        self.machine.make_repo_with_origin(folder, "work:example-app.git")
        subprocess.run(
            [
                "git",
                "-C",
                str(folder),
                "config",
                "url.git@github.com:example-org/.insteadOf",
                "work:",
            ],
            check=True,
        )

        run = self.machine.run(computer="work", cwd=folder)

        self.assertEqual(run.claude, ["--permission-mode", "auto", ON_VERTEX], run.output)

    def test_an_entry_matches_whatever_its_case(self) -> None:
        self.machine.extra_env["PRIVATE_VERTEX_ONLY_REPOS"] = "Example-Org/Example-App"
        folder = self.machine.repos / "example-app"
        self.machine.make_repo_with_origin(folder, LISTED_URL)

        run = self.machine.run(computer="work", cwd=folder)

        self.assertEqual(run.claude, ["--permission-mode", "auto", ON_VERTEX], run.output)

    def test_other_folders_start_as_before(self) -> None:
        unlisted = self.machine.repos / "unlisted"
        self.machine.make_repo_with_origin(unlisted, "git@github.com:example-org/unlisted.git")
        same_name_other_owner = self.machine.repos / "fork"
        self.machine.make_repo_with_origin(
            same_name_other_owner, "git@github.com:someone/example-app.git"
        )
        no_origin = self.machine.repos / "no-origin"
        no_origin.mkdir()
        self.machine.make_git_repo(no_origin)
        for label, folder in {
            "an unlisted repo": unlisted,
            "a repo with a listed name under another owner": same_name_other_owner,
            "a repo with no origin": no_origin,
            "a folder outside git": self.machine.app,
        }.items():
            with self.subTest(label):
                run = self.machine.run(computer="work", cwd=folder)

                self.assertEqual(run.claude, ["--permission-mode", "auto"], run.output)
                self.assertEqual(self.machine.notified(), [])

    def test_a_personal_mac_in_a_listed_repo_starts_as_before(self) -> None:
        folder = self.machine.repos / "example-app"
        self.machine.make_repo_with_origin(folder, LISTED_URL)
        self.machine.unset = {"PRIVATE_VERTEX_ONLY_REPOS", "PRIVATE_VERTEX_PROJECT"}

        run = self.machine.run(computer="air", cwd=folder)

        self.assertEqual(run.claude, ["--permission-mode", "bypassPermissions"], run.output)

    def test_on_the_work_laptop_an_unset_key_refuses_to_start(self) -> None:
        self.machine.unset = {"PRIVATE_VERTEX_ONLY_REPOS"}

        run = self.machine.run(computer="work")

        self.assert_refused(run, "PRIVATE_VERTEX_ONLY_REPOS is unset")

    def test_an_entry_that_is_not_owner_and_name_refuses_to_start(self) -> None:
        for entry in ["example-app", "example-org/example-app/extra", "/example-app"]:
            with self.subTest(entry):
                self.machine.extra_env["PRIVATE_VERTEX_ONLY_REPOS"] = f"{LISTED} {entry}"

                run = self.machine.run(computer="work")

                self.assert_refused(run, f'"{entry}"')

    def test_a_listed_repo_with_no_vertex_project_refuses_to_start(self) -> None:
        folder = self.machine.repos / "example-app"
        self.machine.make_repo_with_origin(folder, LISTED_URL)
        self.machine.extra_env["PRIVATE_VERTEX_PROJECT"] = ""

        run = self.machine.run(computer="work", cwd=folder)

        self.assert_refused(run, "PRIVATE_VERTEX_PROJECT is empty")

    def test_a_listed_repo_refuses_a_callers_own_settings(self) -> None:
        folder = self.machine.repos / "example-app"
        self.machine.make_repo_with_origin(folder, LISTED_URL)
        for args in (["--settings", "{}"], ["--settings={}"]):
            with self.subTest(args):
                run = self.machine.run(*args, computer="work", cwd=folder)

                self.assert_refused(run, "--settings")

    def test_settings_after_a_double_dash_is_the_prompt(self) -> None:
        folder = self.machine.repos / "example-app"
        self.machine.make_repo_with_origin(folder, LISTED_URL)

        run = self.machine.run("--", "--settings", computer="work", cwd=folder)

        self.assertEqual(
            run.claude, ["--permission-mode", "auto", ON_VERTEX, "--", "--settings"], run.output
        )

    def test_an_unlisted_repo_keeps_a_callers_own_settings(self) -> None:
        run = self.machine.run("--settings={}", computer="work")

        self.assertEqual(run.claude, ["--permission-mode", "auto", "--settings={}"], run.output)


class AmpOrb(unittest.TestCase):
    """An Amp orb is never for work, so cc starts there as on a personal Mac."""

    def test_starts_with_permissions_bypassed_and_no_work_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            machine = Machine(Path(tmp))
            machine.unset = {"PRIVATE_VERTEX_ONLY_REPOS"}

            run = machine.run("review this", computer="orb", related=None)

            self.assertEqual(
                run.claude, ["--permission-mode", "bypassPermissions", "review this"], run.output
            )
            self.assertEqual(machine.started(), ["claude"], "no work logins")
            self.assertEqual(run.output, "", "no refusal and no unset-key warning")


class VertexOption(unittest.TestCase):
    """A leading --vertex, which cc-vertex passes, starts a session on Vertex AI anywhere."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))
        self.machine.extra_env["PRIVATE_VERTEX_PROJECT"] = "example-vertex-1234"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_starts_an_unlisted_folder_on_vertex_without_passing_the_option_on(self) -> None:
        run = self.machine.run("--vertex", "--resume", "abc", computer="work")

        self.assertEqual(
            run.claude, ["--permission-mode", "auto", ON_VERTEX, "--resume", "abc"], run.output
        )

    def test_works_before_or_after_unattended_with_the_project_on_any_machine(self) -> None:
        for args in (["--vertex", "--unattended"], ["--unattended", "--vertex"]):
            with self.subTest(args):
                run = self.machine.run(*args, computer="air")

                self.assertEqual(run.claude, ["--permission-mode", "auto", ON_VERTEX], run.output)
                self.assertEqual(self.machine.vertex_settings(), ("example-vertex-1234", "global"))

    def test_in_a_listed_repo_adds_the_setting_once(self) -> None:
        folder = self.machine.repos / "example-app"
        self.machine.make_repo_with_origin(folder, LISTED_URL)
        self.machine.extra_env["PRIVATE_VERTEX_ONLY_REPOS"] = LISTED

        run = self.machine.run("--vertex", computer="work", cwd=folder)

        self.assertEqual(run.claude, ["--permission-mode", "auto", ON_VERTEX], run.output)

    def test_with_no_vertex_project_refuses_to_start(self) -> None:
        self.machine.extra_env["PRIVATE_VERTEX_PROJECT"] = ""

        run = self.machine.run("--vertex", computer="work")

        self.assertEqual(run.status, 2, run.output)
        self.assertIsNone(run.claude, run.output)
        self.assertIn("PRIVATE_VERTEX_PROJECT is empty", run.output)


# Flags cc.bash may pass as a separate argument ahead of the caller's own, each taking exactly one
# value. Any other flag is written as --flag=<value>, so a flag that takes several values can't read
# the caller's arguments as more of its own.
SINGLE_VALUE_FLAGS = {"--append-system-prompt-file", "--permission-mode"}


def arguments_that_could_take_the_callers(added: list[str]) -> list[str]:
    """The arguments cc.bash added that a flag taking several values could read past."""
    found = []
    rest = iter(added)
    for arg in rest:
        if arg in SINGLE_VALUE_FLAGS:
            next(rest, None)
        elif not (arg.startswith("--") and "=" in arg):
            found.append(arg)
    return found


class AddedArguments(unittest.TestCase):
    def test_leave_the_callers_arguments_to_the_caller(self) -> None:
        cases = {
            "personal mac": ("air", []),
            "work laptop": ("work", []),
            "a cloned related repo": ("work", ["infra"]),
            "a related repo that is not cloned": ("work", ["infra", "missing"]),
        }
        for label, (computer, related) in cases.items():
            with self.subTest(label):
                with tempfile.TemporaryDirectory() as tmp:
                    machine = Machine(Path(tmp))
                    machine.sibling("infra")

                    run = machine.run_with_map(related, "review this", computer=computer)

                assert run.claude is not None, run.output
                self.assertEqual(run.claude[-1], "review this", run.output)
                self.assertEqual(arguments_that_could_take_the_callers(run.claude[:-1]), [])

    def test_leave_the_callers_arguments_to_the_caller_in_a_vertex_only_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            machine = Machine(Path(tmp))
            folder = machine.repos / "example-app"
            machine.make_repo_with_origin(folder, LISTED_URL)
            machine.extra_env["PRIVATE_VERTEX_PROJECT"] = "example-vertex-1234"
            machine.extra_env["PRIVATE_VERTEX_ONLY_REPOS"] = LISTED

            run = machine.run("review this", computer="work", cwd=folder)

        assert run.claude is not None, run.output
        self.assertIn(ON_VERTEX, run.claude)
        self.assertEqual(run.claude[-1], "review this", run.output)
        self.assertEqual(arguments_that_could_take_the_callers(run.claude[:-1]), [])


class Arguments(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._stubs_tmp = tempfile.TemporaryDirectory()
        cls.stubs = write_stubs(Path(cls._stubs_tmp.name) / "stubs")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._stubs_tmp.cleanup()  # resets the read-only folder's permissions first

    def test_a_stub_cannot_write_beside_itself_in_the_shared_folder(self) -> None:
        with self.assertRaises(PermissionError):
            (self.stubs / "written-by-an-example").write_text("x")

    @settings(max_examples=50, deadline=None)
    # A process argument can't hold a NUL or an unpaired surrogate, so those are left out
    @given(
        st.lists(
            st.text(
                st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
                max_size=12,
            )
        )
    )
    def test_reach_claude_unchanged(self, args: list[str]) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = Machine(Path(tmp), self.stubs).run(*args)

        self.assertEqual(run.claude, ["--permission-mode", "bypassPermissions", *args], run.output)


if __name__ == "__main__":
    unittest.main()
