#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Tests for tools/neovim/update.bash's check that every tflint on PATH is the cask's.

Run with: uv run tools/neovim/tests/test_update.py

Each test runs the real update.bash under macOS's own bash with `env -i`, a throwaway HOME and a
fake Homebrew prefix. Stubs stand in for `nvim`, `uv`, `npm` and `node`, so no test reaches the real
tools. The `brew` stub answers only `--caskroom` and exits 2 on any other call, so a test fails if
the script ever bundles, upgrades or uninstalls. The HOME already holds the config.nvim clone, and
the `git` stub exits 2, so a test fails if the script ever clones.
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
SCRIPT = REPO / "tools/neovim/update.bash"

BREW_STUB = """#!/bin/bash
echo "$*" >> "${BREW_LOG}"
if [[ "$*" == "--caskroom" ]]; then
  echo "${FAKE_CASKROOM}"
  exit 0
fi
echo "unexpected brew call: $*" >&2
exit 2
"""

NVIM_STUB = """#!/bin/bash
echo "$*" >> "${NVIM_LOG}"
"""

FORMULA_FIX = (
    "brew uninstall --formula tflint && brew reinstall --cask terraform-linters/tap/tflint"
)
REINSTALL = "brew reinstall --cask terraform-linters/tap/tflint"


@dataclass(frozen=True)
class Run:
    status: int
    output: str
    brew: list[str]
    nvim: list[str]


class Machine:
    """A throwaway HOME and Homebrew prefix, with a PATH built from the folders a test adds."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.home = root / "home"
        self.home.mkdir()
        # An installed machine already has the clone install.bash makes, so the update skips it
        (self.home / "Repos/ooloth/config.nvim").mkdir(parents=True)
        self.stubs = root / "stubs"
        self.stubs.mkdir()
        for name, body in {
            "brew": BREW_STUB,
            "nvim": NVIM_STUB,
            "uv": "#!/bin/bash\n",
            "npm": "#!/bin/bash\n",
            "node": "#!/bin/bash\n",
            "git": '#!/bin/bash\necho "unexpected git $*" >&2\nexit 2\n',
        }.items():
            stub = self.stubs / name
            stub.write_text(body)
            stub.chmod(0o755)
        self.caskroom = root / "prefix/Caskroom"
        self.path: list[Path] = []

    def executable(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/bash\n")
        path.chmod(0o755)
        return path

    def bin_linking_to(self, name: str, target: Path) -> None:
        """Add a PATH folder whose `tflint` is a link to `target`, as Homebrew links its bin."""
        folder = self.root / name
        folder.mkdir()
        (folder / "tflint").symlink_to(target)
        self.path.append(folder)

    def cask_tflint(self) -> Path:
        return self.executable(self.caskroom / "tflint/0.66.0/tflint")

    def formula_tflint(self) -> Path:
        return self.executable(self.root / "prefix/Cellar/tflint/0.61.0/bin/tflint")

    def run(self) -> Run:
        brew_log = self.root / "brew.log"
        nvim_log = self.root / "nvim.log"
        path = ":".join(str(p) for p in [self.stubs, *self.path]) + ":/usr/bin:/bin"
        result = subprocess.run(
            [
                "env",
                "-i",
                f"HOME={self.home}",
                f"PATH={path}",
                f"BREW_LOG={brew_log}",
                f"NVIM_LOG={nvim_log}",
                f"FAKE_CASKROOM={self.caskroom}",
                "/bin/bash",
                str(SCRIPT),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        return Run(
            status=result.returncode,
            output=result.stdout + result.stderr,
            brew=brew_log.read_text().splitlines() if brew_log.exists() else [],
            nvim=nvim_log.read_text().splitlines() if nvim_log.exists() else [],
        )


class TflintOnPathTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.machine = Machine(Path(folder.name))

    def test_the_cask_tflint_alone_on_path_passes(self) -> None:
        self.machine.bin_linking_to("brew-bin", self.machine.cask_tflint())
        run = self.machine.run()
        self.assertEqual(run.status, 0, run.output)

    def test_the_cask_tflint_listed_twice_on_path_passes(self) -> None:
        cask = self.machine.cask_tflint()
        self.machine.bin_linking_to("brew-bin", cask)
        self.machine.bin_linking_to("brew-bin-again", cask)
        run = self.machine.run()
        self.assertEqual(run.status, 0, run.output)

    def test_the_old_formula_ahead_of_the_cask_fails_and_prints_the_formula_fix(self) -> None:
        self.machine.bin_linking_to("brew-bin", self.machine.formula_tflint())
        self.machine.bin_linking_to("cask-bin", self.machine.cask_tflint())
        run = self.machine.run()
        self.assertEqual(run.status, 1, run.output)
        self.assertIn(f"{self.machine.root}/brew-bin/tflint", run.output)
        self.assertIn("Cellar/tflint/0.61.0/bin/tflint", run.output)
        self.assertIn(FORMULA_FIX, run.output)

    def test_a_non_homebrew_tflint_after_the_cask_fails_without_the_formula_fix(self) -> None:
        self.machine.bin_linking_to("brew-bin", self.machine.cask_tflint())
        go_tflint = self.machine.executable(self.machine.root / "go/bin/tflint")
        self.machine.path.append(go_tflint.parent)
        run = self.machine.run()
        self.assertEqual(run.status, 1, run.output)
        self.assertIn(str(go_tflint), run.output)
        self.assertNotIn(FORMULA_FIX, run.output)

    def test_no_tflint_on_path_fails_and_prints_the_reinstall(self) -> None:
        run = self.machine.run()
        self.assertEqual(run.status, 1, run.output)
        self.assertIn(REINSTALL, run.output)
        self.assertNotIn(FORMULA_FIX, run.output)

    def test_a_failing_run_still_restores_the_lazy_plugins(self) -> None:
        run = self.machine.run()
        self.assertEqual(run.status, 1, run.output)
        self.assertIn("--headless +Lazy! restore +qa", run.nvim)

    def test_brew_is_asked_only_for_the_caskroom(self) -> None:
        self.machine.bin_linking_to("brew-bin", self.machine.formula_tflint())
        run = self.machine.run()
        self.assertEqual(run.brew, ["--caskroom"], run.output)


if __name__ == "__main__":
    unittest.main()
