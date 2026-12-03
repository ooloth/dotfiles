#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Tests for which steps `u <tool>` runs for one tool, and for which scripts may run `brew bundle`.

Run with: uv run features/update/tests/test_tools.py

Each test runs `u` in the throwaway HOME from update_home.py and adds a fake tool with any of a
Brewfile, an update.bash and a link.bash. A `brew` stub on PATH records each call, and the fake
update.bash and link.bash each append a line to one log, so a test reads which steps ran and in what
order. A `curl` stub stands in for preflight's network check.
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

# Running as a script puts this folder on the import path; pytest's importlib mode does not
sys.path.insert(0, str(Path(__file__).resolve().parent))

from update_home import REPO, UpdateHome  # noqa: E402  (from the folder inserted above)

FAIL = "#!/usr/bin/env bash\necho 'preflight says no' >&2\nexit 1\n"


@dataclass(frozen=True)
class Run:
    status: int
    output: str
    # Each step in the order it ran: "brew <args>", "update <tool>" or "link <tool>"
    steps: list[str]


class FakeHome(UpdateHome):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.log = root / "steps.log"
        self.log.touch()
        self.stub("curl", "exit 0\n")
        self.brew_status = 0
        self._write_brew()

    def _write_brew(self) -> None:
        self.stub("brew", f"echo \"brew $*\" >> '{self.log}'\nexit {self.brew_status}\n")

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
        link_fails: bool = False,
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
            body = f"echo 'link {name}' >> '{self.log}'\n" + ("exit 1\n" if link_fails else "")
            (folder / "link.bash").write_text("#!/usr/bin/env bash\n" + body)
        if preflight is not None:
            (folder / "preflight.bash").write_text(preflight)
        return folder

    def u(self, *args: str) -> Run:
        finished = self.run("features/update/tools.bash", *args)
        return Run(
            status=finished.status,
            output=finished.output,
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

    def test_a_tool_is_linked_after_its_update_script_runs(self) -> None:
        # Such as tmux, whose update.bash doesn't link
        self.home.tool("tmux", brewfile=True, update=True, link=True)
        run = self.home.u("tmux")
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(run.steps, [self.bundle("tmux"), "update tmux", "link tmux"])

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

    def test_a_failed_link_step_fails(self) -> None:
        self.home.tool("agents", link=True, link_fails=True)
        run = self.home.u("agents")
        self.assertNotEqual(run.status, 0)
        self.assertEqual(run.steps, ["link agents"])

    def test_a_failed_preflight_runs_nothing(self) -> None:
        self.home.tool("docker-user", brewfile=True, update=True, preflight=FAIL)
        run = self.home.u("docker-user")
        self.assertNotEqual(run.status, 0)
        self.assertIn("preflight says no", run.output)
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
        """No tools/*/update.bash but homebrew's runs `brew bundle` or `brew upgrade`. A full `u`
        bundles every tool's Brewfile once, through Brewfile.generated in the homebrew step, and
        `u <tool>` bundles that tool's Brewfile in tools.bash, so a bundle in a tool's update.bash
        only repeats work, about 5.5 s each time (commit 58bfab74).
        """
        brew_step = re.compile(r"\bbrew\s+(bundle|upgrade)\b")
        scripts = sorted(REPO.glob("tools/*/update.bash"))
        self.assertTrue(scripts, "found no tools/*/update.bash to check")
        offenders = [
            str(path.relative_to(REPO))
            for path in scripts
            if path.parent.name != "homebrew"
            and any(
                brew_step.search(line) and not line.lstrip().startswith("#")
                for line in path.read_text(encoding="utf-8").splitlines()
            )
        ]
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
