#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Tests for which steps `u <tool>` runs for one tool, and for which scripts may run `brew bundle`.

Run with: uv run features/update/tests/test_tools.py

Each test builds a throwaway HOME holding a repo at ~/Repos/ooloth/dotfiles, the install path in
utils.bash, links in the real tools.bash, preflight.bash and bash utils, and adds a fake tool with
any of a Brewfile, an update.bash and a link.bash. A `brew` stub on PATH records each call, and the
fake update.bash and link.bash leave a marker file, so a test reads which steps ran and in what
order. A `curl` stub stands in for preflight's network check. Everything runs under macOS's own
bash 3.2, the way CI does.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

LINKED = [
    "tools/bash/utils.bash",
    "tools/bash/private-env.bash",
    "tools/macos/utils.bash",
    "features/update/tools.bash",
    "features/update/preflight.bash",
]

# The scripts a full `u` runs before and after the other tools' updates, as tools.bash lists them
ALWAYS_RUN = [
    "features/update/mode.bash",
    "features/update/symlinks.bash",
    "tools/uv/update.bash",
    "tools/node/update.bash",
    "tools/claude/update.bash",
    "tools/homebrew/update.bash",
    "features/check/dotfiles.bash",
]

PASS = "#!/usr/bin/env bash\nexit 0\n"
FAIL = "#!/usr/bin/env bash\necho 'preflight says no' >&2\nexit 1\n"


@dataclass(frozen=True)
class Run:
    status: int
    output: str
    # Each step in the order it ran: "brew <args>", "update <tool>" or "link <tool>"
    steps: list[str]


class FakeHome:
    def __init__(self, root: Path) -> None:
        self.home = root
        self.repo = root / "Repos/ooloth/dotfiles"
        for path in LINKED:
            target = self.repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(REPO / path)
        for path in ALWAYS_RUN:
            stub = self.repo / path
            stub.parent.mkdir(parents=True, exist_ok=True)
            stub.write_text(PASS)
        self.log = root / "steps.log"
        self.log.touch()
        self.bin = root / "bin"
        self.bin.mkdir()
        self._stub("curl", "exit 0\n")
        self.brew_status = 0
        self._write_brew()

    def _stub(self, name: str, body: str) -> None:
        stub = self.bin / name
        stub.write_text("#!/bin/sh\n" + body)
        stub.chmod(0o755)

    def _write_brew(self) -> None:
        self._stub("brew", f"echo \"brew $*\" >> '{self.log}'\nexit {self.brew_status}\n")

    def brew_fails(self) -> None:
        self.brew_status = 1
        self._write_brew()

    def tool(
        self,
        name: str,
        *,
        brewfile: bool = False,
        update: bool = False,
        link: bool = False,
        update_fails: bool = False,
        preflight: str | None = None,
    ) -> Path:
        folder = self.repo / "tools" / name
        folder.mkdir(parents=True)
        if brewfile:
            (folder / "Brewfile").write_text(f'brew "{name}"\n')
        if update:
            body = f"echo 'update {name}' >> '{self.log}'\n" + ("exit 1\n" if update_fails else "")
            (folder / "update.bash").write_text("#!/usr/bin/env bash\n" + body)
        if link:
            (folder / "link.bash").write_text(
                f"#!/usr/bin/env bash\necho 'link {name}' >> '{self.log}'\n"
            )
        if preflight is not None:
            (folder / "preflight.bash").write_text(preflight)
        return folder

    def u(self, *args: str) -> Run:
        env = {**os.environ, "HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}"}
        result = subprocess.run(
            ["/bin/bash", str(self.repo / "features/update/tools.bash"), *args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        return Run(
            status=result.returncode,
            output=result.stdout + result.stderr,
            steps=self.log.read_text().splitlines(),
        )


class OneToolTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = FakeHome(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def bundle(self, name: str) -> str:
        return f"brew bundle --file={self.home.repo}/tools/{name}/Brewfile"

    def test_a_tool_with_only_a_brewfile_is_bundled(self) -> None:
        self.home.tool("lazygit", brewfile=True)
        run = self.home.u("lazygit")
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.steps, [self.bundle("lazygit")])

    def test_the_brewfile_is_bundled_before_the_update_runs(self) -> None:
        self.home.tool("neovim", brewfile=True, update=True)
        run = self.home.u("neovim")
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.steps, [self.bundle("neovim"), "update neovim"])

    def test_a_tool_with_only_a_link_script_is_linked(self) -> None:
        self.home.tool("agents", link=True)
        run = self.home.u("agents")
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.steps, ["link agents"])

    def test_a_brewfile_and_link_script_are_both_run(self) -> None:
        self.home.tool("zed", brewfile=True, link=True)
        run = self.home.u("zed")
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.steps, [self.bundle("zed"), "link zed"])

    def test_an_update_script_owns_its_tools_link_step(self) -> None:
        self.home.tool("claude-like", update=True, link=True)
        run = self.home.u("claude-like")
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.steps, ["update claude-like"])

    def test_a_tool_with_nothing_to_run_fails_and_says_which(self) -> None:
        self.home.tool("empty")
        run = self.home.u("empty")
        self.assertEqual(run.status, 1)
        self.assertIn("empty", run.output)
        self.assertEqual(run.steps, [])

    def test_a_tool_that_does_not_exist_fails_and_says_which(self) -> None:
        run = self.home.u("nonesuch")
        self.assertEqual(run.status, 1)
        self.assertIn("nonesuch", run.output)
        self.assertEqual(run.steps, [])

    def test_a_failed_bundle_still_runs_the_update_and_fails(self) -> None:
        self.home.tool("neovim", brewfile=True, update=True)
        self.home.brew_fails()
        run = self.home.u("neovim")
        self.assertNotEqual(run.status, 0)
        self.assertEqual(run.steps, [self.bundle("neovim"), "update neovim"])

    def test_a_failed_update_fails(self) -> None:
        self.home.tool("neovim", brewfile=True, update=True, update_fails=True)
        run = self.home.u("neovim")
        self.assertNotEqual(run.status, 0)

    def test_a_failed_preflight_runs_nothing(self) -> None:
        self.home.tool("docker-user", brewfile=True, update=True, preflight=FAIL)
        run = self.home.u("docker-user")
        self.assertNotEqual(run.status, 0)
        self.assertEqual(run.steps, [])


class FullRunTest(unittest.TestCase):
    def test_a_full_run_leaves_each_tools_brewfile_to_the_homebrew_step(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = FakeHome(Path(tmp))
            home.tool("neovim", brewfile=True, update=True)
            run = home.u()
            self.assertEqual(run.status, 0, run.output)
            self.assertEqual(run.steps, ["update neovim"])


class OnlyTheDispatcherBundlesTest(unittest.TestCase):
    def test_no_tools_update_script_bundles_or_upgrades(self) -> None:
        # docs/invariants/tools.md: the homebrew step bundles and upgrades every Brewfile in a full
        # run, and tools.bash bundles one tool's Brewfile for `u <tool>`
        brew_step = re.compile(r"\bbrew\s+(bundle|upgrade)\b")
        offenders = [
            str(path.relative_to(REPO))
            for path in sorted(REPO.glob("tools/*/update.bash"))
            if path.parent.name not in ("homebrew", "@archive")
            and any(
                brew_step.search(line) and not line.lstrip().startswith("#")
                for line in path.read_text().splitlines()
            )
        ]
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
