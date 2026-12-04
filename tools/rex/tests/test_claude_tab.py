#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["hypothesis"]
# ///
"""Tests for tools/rex/claude-tab.bash, which opens a Rex tab running Claude Code through cc.bash.

Run with: uv run tools/rex/tests/test_claude_tab.py

Each test builds a throwaway HOME holding the repo at ~/Repos/ooloth/dotfiles, the install path in
utils.bash, and runs the launcher under macOS's own bash. A `rex` stub on PATH records the arguments
of every call. It answers `whoami` for the pane in $REX_BLOCK with the session the test sets,
refuses a pane's ID given to `window ls -s` as current Rex does, and for `window new` it does what
the real tab would: it runs the command after `--` in the `-c` directory.
A `claude` stub records the arguments cc.bash hands it, so a test sees the permission mode the tab's
Claude would really start with, and nothing reaches the real Rex or Claude Code.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

REPO = Path(__file__).resolve().parent.parent.parent.parent
SCRIPT = Path("tools/rex/claude-tab.bash")
CC = Path("tools/claude/cc.bash")

WINDOW_JSON = '{"window_id":"window:1","block_ids":["block:1"]}'
# What `REX_BLOCK=<pane> rex whoami --json` prints for the pane, trimmed. __BLOCK__ stands for the
# REX_BLOCK the stub was given, as Rex names the pane it was asked about.
HERE = '{"session_id":"session:here","block_id":"__BLOCK__","window_id":"window:here"}'

# Records each call's arguments in its own numbered file, and for `whoami` the REX_BLOCK it was
# given after them. `whoami` prints $REX_WHOAMI, or fails when $REX_WHOAMI_FAILS is set. `window ls`
# refuses a pane's ID given as -s with the error rex 0.1.0-preview.16 prints. `window new` prints
# what the real one prints with --json, or $REX_WINDOW_JSON when it is set, then runs the tab's
# command in the tab's directory, as the real tab would.
REX_STUB = f"""#!/bin/bash
window_json='{WINDOW_JSON}'
calls=("${{REX_LOG}}"/*)
[[ -e "${{calls[0]}}" ]] || calls=()
log="${{REX_LOG}}/$(printf '%03d' "${{#calls[@]}}")"
for arg in "$@"; do printf '%s\\0' "$arg"; done > "${{log}}"
case "$1 $2" in
  "whoami --json")
    printf 'REX_BLOCK=%s\\0' "${{REX_BLOCK:-}}" >> "${{log}}"
    if [[ -n "${{REX_WHOAMI_FAILS:-}}" ]]; then echo "Error: no server" >&2; exit 3; fi
    printf '%s\\n' "${{REX_WHOAMI//__BLOCK__/${{REX_BLOCK:-}}}}"
    exit 0
    ;;
  "window ls")
    if [[ "$3" == "-s" && "$4" == block:* ]]; then
      echo "Error: session target \"$4\" not found: \"$4\" is a block ID, not a session" >&2
      exit 1
    fi
    echo '{{"session_id":"session:here","windows":[]}}'
    exit 0
    ;;
  *) json="${{REX_WINDOW_JSON:-${{window_json}}}}" ;;
esac
dir=""
while [[ $# -gt 0 && "$1" != "--" ]]; do
  if [[ "$1" == "-c" ]]; then dir="$2"; shift; fi
  shift
done
shift
echo "${{json}}"
(cd "${{dir}}" && "$@") > "${{TAB_LOG}}" 2>&1
"""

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
"""


@dataclass(frozen=True)
class Run:
    status: int
    stdout: str
    stderr: str
    rex_calls: list[list[str]]
    claude: list[str] | None

    @property
    def rex(self) -> list[str] | None:
        """The call that opened the tab, which is always the last one."""
        return self.rex_calls[-1] if self.rex_calls else None


def _read_args(log: Path) -> list[str] | None:
    # Bytes, because reading text would turn each \r into \n
    return log.read_bytes().decode().split("\0")[:-1] if log.exists() else None


class Machine:
    """A temporary HOME, a folder of sibling repos, and stubs for rex and claude."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.home = self.root / "home"
        dotfiles = self.home / "Repos" / "ooloth" / "dotfiles"
        dotfiles.parent.mkdir(parents=True)
        dotfiles.symlink_to(REPO)
        self.repos = self.root / "repos"
        self.app = self.repos / "app"
        self.app.mkdir(parents=True)
        self.stubs = self.root / "stubs"
        self.stubs.mkdir()
        for name, body in (("rex", REX_STUB), ("claude", CLAUDE_STUB)):
            stub = self.stubs / name
            stub.write_text(body)
            stub.chmod(0o755)
        self._rex_log = self.root / "rex-calls"
        self._claude_log = self.root / "claude.log"
        self.tab_log = self.root / "tab.log"

    def run(
        self,
        *args: str,
        computer: str = "air",
        pane: str | None = "block:here",
        whoami: str = HERE,
        whoami_fails: bool = False,
        window_json: str | None = None,
        script: Path | None = None,
        cwd: Path | None = None,
        related: str = "",
    ) -> Run:
        """Run the launcher, by default the shipped one, as an agent in a Rex pane would, with
        PRIVATE_RELATED_REPOS set to `related`."""
        shutil.rmtree(self._rex_log, ignore_errors=True)
        self._rex_log.mkdir()
        self._claude_log.unlink(missing_ok=True)
        env = {
            "HOME": str(self.home),
            "PATH": f"{self.stubs}:/usr/bin:/bin:/usr/sbin:/sbin",
            "REX_LOG": str(self._rex_log),
            "CLAUDE_LOG": str(self._claude_log),
            "TAB_LOG": str(self.tab_log),
            "COMPUTER": computer,
            "REX_WHOAMI": whoami,
            # Set even when empty, so cc.bash keeps it rather than reading the repo's private.env
            "PRIVATE_RELATED_REPOS": related,
            # Set, so the work laptop's cc.bash doesn't refuse to start for want of it
            "PRIVATE_VERTEX_ONLY_REPOS": "",
        }
        if whoami_fails:
            env["REX_WHOAMI_FAILS"] = "1"
        if window_json is not None:
            env["REX_WINDOW_JSON"] = window_json
        # Rex sets REX_BLOCK, the pane's id, in every pane it opens; REX_SESSION is not read
        if pane is not None:
            env["REX_BLOCK"] = pane
        result = subprocess.run(
            ["/bin/bash", str(script or REPO / SCRIPT), *args],
            cwd=cwd or self.root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        return Run(
            result.returncode,
            result.stdout,
            result.stderr,
            [_read_args(call) or [] for call in sorted(self._rex_log.iterdir())],
            _read_args(self._claude_log),
        )


class MachineTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.machine = Machine(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()


class PermissionMode(MachineTest):
    def test_work_laptop_tab_starts_claude_in_auto_mode(self) -> None:
        run = self.machine.run("Review", str(self.machine.app), "/review", computer="work")

        self.assertEqual(run.status, 0, run.stderr)
        self.assertEqual(run.claude, ["--permission-mode", "auto", "/review"], run.stderr)

    def test_personal_mac_tabs_start_claude_with_permissions_bypassed(self) -> None:
        for computer in ("air", "mini"):
            with self.subTest(computer=computer):
                run = self.machine.run(
                    "Review", str(self.machine.app), "/review", computer=computer
                )

                self.assertEqual(
                    run.claude, ["--permission-mode", "bypassPermissions", "/review"], run.stderr
                )


class RelatedRepos(MachineTest):
    def test_tab_gets_the_related_repo_hint_cc_adds(self) -> None:
        app = self.machine.repos / "example-app"
        app.mkdir()
        infra = self.machine.repos / "example-infra"
        infra.mkdir()

        run = self.machine.run(
            "Review", str(app), "/review", computer="work", related="example-app=example-infra"
        )

        assert run.claude is not None, run.stderr
        self.assertEqual(
            run.claude[:3], ["--permission-mode", "auto", "--append-system-prompt-file"]
        )
        self.assertIn(f"Related repo: `example-infra` at `{infra}`.", run.claude[3])
        self.assertEqual(run.claude[4:], ["/review"])


class TabRequest(MachineTest):
    def test_opens_the_named_tab_in_the_panes_session_and_directory(self) -> None:
        run = self.machine.run(
            "PR 573 (alice): review-code", "repos/app", "/review", cwd=self.machine.root
        )

        self.assertEqual(run.status, 0, run.stderr)
        self.assertEqual(
            run.rex,
            [
                "window",
                "new",
                "-s",
                "session:here",
                "PR 573 (alice): review-code",
                "-c",
                str(self.machine.app),
                "--focus=false",
                "--json",
                "--",
                "bash",
                str(REPO / CC),
                "/review",
            ],
        )

    def test_a_tab_opened_with_s_leaves_rex_focus_where_it_was(self) -> None:
        # Rex.app keeps showing its tab when the server's focus moves, and sends key bindings to the
        # server's focused pane, so a new tab that took focus would get every key pressed in the tab
        # still on screen.
        run = self.machine.run("-s", "session:other", "Review", str(self.machine.app))

        self.assertEqual(run.status, 0, run.stderr)
        assert run.rex is not None
        self.assertIn("--focus=false", run.rex)

    def test_s_names_another_session_without_listing_the_panes(self) -> None:
        run = self.machine.run("-s", "session:other", "Review", str(self.machine.app))

        self.assertEqual(run.status, 0, run.stderr)
        self.assertEqual(len(run.rex_calls), 1, run.rex_calls)
        assert run.rex is not None
        self.assertEqual(run.rex[:4], ["window", "new", "-s", "session:other"])

    def test_s_works_with_no_session_in_the_environment(self) -> None:
        run = self.machine.run("-s", "session:other", "Review", str(self.machine.app), pane=None)

        self.assertEqual(run.status, 0, run.stderr)
        assert run.rex is not None
        self.assertEqual(run.rex[2:4], ["-s", "session:other"])

    def test_prints_rex_json_so_the_caller_gets_the_pane_id(self) -> None:
        run = self.machine.run("Review", str(self.machine.app))

        self.assertEqual(json.loads(run.stdout)["block_ids"], ["block:1"])

    def test_with_no_claude_arguments_claude_gets_only_its_mode(self) -> None:
        run = self.machine.run("Review", str(self.machine.app))

        self.assertEqual(run.claude, ["--permission-mode", "bypassPermissions"], run.stderr)

    @settings(max_examples=25, deadline=None)
    @given(
        st.lists(
            st.text(
                alphabet=st.characters(blacklist_categories=["Cs", "Cc"]), min_size=1, max_size=20
            ),
            min_size=1,
            max_size=3,
        )
    )
    def test_claude_arguments_arrive_unchanged(self, args: list[str]) -> None:
        # A first argument starting with - would read as a claude flag, which is the caller's to pass
        run = self.machine.run("Review", str(self.machine.app), *args)

        self.assertEqual(run.status, 0, run.stderr)
        assert run.claude is not None
        self.assertEqual(run.claude[2:], args)


class PaneSession(MachineTest):
    """Without -s, the tab opens in the session that holds the pane the launcher runs in."""

    def git(self, *args: str, cwd: Path) -> None:
        env = {
            "HOME": str(self.machine.home),
            "PATH": "/usr/bin:/bin",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, check=True)

    def test_whoami_names_the_panes_session_then_that_session_gets_the_tab(self) -> None:
        run = self.machine.run("Review", str(self.machine.app), pane="block:caller")

        self.assertEqual(run.status, 0, run.stderr)
        self.assertEqual(
            [call[:4] for call in run.rex_calls],
            [
                ["whoami", "--json", "REX_BLOCK=block:caller"],
                ["window", "new", "-s", "session:here"],
            ],
        )

    def test_a_repositorys_tab_opens_in_the_panes_session_too(self) -> None:
        clone = self.machine.repos / "web"
        clone.mkdir()
        self.git("init", "-q", "-b", "main", cwd=clone)
        self.git("remote", "add", "origin", "git@github.com:ooloth/web.git", cwd=clone)

        run = self.machine.run("Review", str(clone))

        self.assertEqual(run.status, 0, run.stderr)
        assert run.rex is not None
        self.assertEqual(run.rex[:4], ["window", "new", "-s", "session:here"])
        self.assertNotIn(["session", "list"], [call[:2] for call in run.rex_calls])
        self.assertNotIn(["session", "new"], [call[:2] for call in run.rex_calls])

    def test_the_output_names_the_panes_session(self) -> None:
        run = self.machine.run("Review", str(self.machine.app))

        self.assertEqual(json.loads(run.stdout)["session_id"], "session:here", run.stderr)
        self.assertEqual(json.loads(run.stdout)["block_ids"], ["block:1"])

    def test_s_output_names_the_session_it_was_given(self) -> None:
        run = self.machine.run("-s", "session:other", "Review", str(self.machine.app))

        self.assertEqual(json.loads(run.stdout)["session_id"], "session:other", run.stderr)

    def test_a_failed_whoami_opens_nothing(self) -> None:
        run = self.machine.run("Review", str(self.machine.app), whoami_fails=True)

        self.assertNotEqual(run.status, 0)
        self.assertEqual([call[:2] for call in run.rex_calls], [["whoami", "--json"]])

    def test_a_whoami_that_names_no_session_opens_nothing(self) -> None:
        for whoami in (
            "not json",
            '{"block_id":"__BLOCK__"}',
            '{"session_id":"","block_id":"__BLOCK__"}',
            '{"session_id":null,"block_id":null}',
        ):
            with self.subTest(whoami=whoami):
                run = self.machine.run("Review", str(self.machine.app), whoami=whoami)

                self.assertNotEqual(run.status, 0)
                self.assertEqual([call[:2] for call in run.rex_calls], [["whoami", "--json"]])

    def test_a_whoami_about_another_pane_opens_nothing(self) -> None:
        run = self.machine.run(
            "Review",
            str(self.machine.app),
            whoami='{"session_id":"session:there","block_id":"block:other"}',
        )

        self.assertNotEqual(run.status, 0)
        self.assertEqual([call[:2] for call in run.rex_calls], [["whoami", "--json"]])

    def test_a_new_tab_without_a_pane_is_refused(self) -> None:
        run = self.machine.run(
            "Review", str(self.machine.app), window_json='{"window_id":"window:1","block_ids":[]}'
        )

        self.assertNotEqual(run.status, 0)
        self.assertEqual(run.stdout, "")
        self.assertIn("no pane", run.stderr)


class UsageErrors(MachineTest):
    def assert_refused(self, run: Run, message: str) -> None:
        self.assertEqual(run.status, 2, run.stderr)
        self.assertIn(message, run.stderr)
        self.assertEqual(run.rex_calls, [], "no Rex call may run")

    def test_no_arguments(self) -> None:
        self.assert_refused(self.machine.run(), "Usage:")

    def test_name_without_directory(self) -> None:
        self.assert_refused(self.machine.run("Review"), "Usage:")

    def test_directory_that_does_not_exist(self) -> None:
        missing = self.machine.root / "missing"

        self.assert_refused(
            self.machine.run("Review", str(missing)), f"No such directory: {missing}"
        )

    def test_outside_a_rex_pane(self) -> None:
        run = self.machine.run("Review", str(self.machine.app), pane=None)

        self.assert_refused(run, "REX_BLOCK is not set")

    def test_empty_pane(self) -> None:
        run = self.machine.run("Review", str(self.machine.app), pane="")

        self.assert_refused(run, "REX_BLOCK is not set")

    def test_a_rex_pane_without_rex_session_opens_the_tab(self) -> None:
        run = self.machine.run("Review", str(self.machine.app))

        self.assertEqual(run.status, 0, run.stderr)

    def test_s_without_a_session(self) -> None:
        self.assert_refused(self.machine.run("-s"), "Usage:")

    def test_no_cc_beside_the_launcher(self) -> None:
        copy = self.machine.root / "checkout" / SCRIPT
        copy.parent.mkdir(parents=True)
        shutil.copy(REPO / SCRIPT, copy)

        run = self.machine.run("Review", str(self.machine.app), script=copy)

        self.assert_refused(run, "No cc.bash at")


class OwnCheckout(MachineTest):
    def test_a_copy_of_the_launcher_runs_its_own_checkouts_cc(self) -> None:
        checkout = self.machine.root / "checkout"
        copy = checkout / SCRIPT
        copy.parent.mkdir(parents=True)
        shutil.copy(REPO / SCRIPT, copy)
        own_cc = checkout / CC
        own_cc.parent.mkdir(parents=True)
        own_cc.write_text('printf "%s\\0" own-cc "$@" > "${CLAUDE_LOG}"\n')

        run = self.machine.run("Review", str(self.machine.app), "/review", script=copy)

        self.assertEqual(run.status, 0, run.stderr)
        assert run.rex is not None
        self.assertEqual(run.rex[-2], str(own_cc))
        self.assertEqual(run.claude, ["own-cc", "/review"])


if __name__ == "__main__":
    unittest.main()
