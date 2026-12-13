"""Tests for scripts/checks/tests.bash and the root conftest.py's check on where test files sit.

Run with: uv run --locked pytest scripts/checks/tests/test_tests_bash.py

The tests.bash tests run the script under /bin/bash with a `uv` stub first on PATH. The stub
logs its arguments and exits with the status a test asks for, so no test starts the real suite. The
layout tests run pytest in a temporary folder holding copies of the repo's pytest.toml and
conftest.py, with a stray test file or without one.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
TESTS_BASH = REPO / "scripts" / "checks" / "tests.bash"

UV_STUB = """#!/bin/bash
echo "$*" >> "${UV_LOG}"
exit "${UV_EXIT:-0}"
"""


@dataclass(frozen=True)
class Run:
    status: int
    output: str
    uv: list[str]


class TestsBashTest(unittest.TestCase):
    """tests.bash starts pytest through uv as the checks require, and fails when pytest does."""

    stubs: Path
    _stub_dir: tempfile.TemporaryDirectory[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls._stub_dir = tempfile.TemporaryDirectory()
        cls.stubs = Path(cls._stub_dir.name).resolve()
        uv = cls.stubs / "uv"
        uv.write_text(UV_STUB)
        uv.chmod(0o555)
        cls.stubs.chmod(0o555)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.stubs.chmod(0o755)
        cls._stub_dir.cleanup()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_tests_bash(self, uv_exit: int = 0) -> Run:
        log = self.root / "uv.log"
        log.write_text("")
        env = {
            "HOME": str(self.root),
            "PATH": f"{self.stubs}:/usr/bin:/bin",
            "UV_LOG": str(log),
            "UV_EXIT": str(uv_exit),
        }
        # A path keeps tests.bash from starting the link.bash check alongside pytest.
        result = subprocess.run(
            ["/bin/bash", str(TESTS_BASH), str(Path(__file__).resolve())],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        calls = [line for line in log.read_text().splitlines() if line]
        return Run(result.returncode, result.stdout + result.stderr, calls)

    def test_pytest_starts_from_the_locked_project_with_an_exact_environment(self) -> None:
        run = self.run_tests_bash()
        self.assertEqual(run.status, 0, run.output)
        self.assertEqual(len(run.uv), 1, run.uv)
        before_pytest = run.uv[0].split(" pytest ")[0].split()
        self.assertEqual(before_pytest[0], "run")
        self.assertIn("--locked", before_pytest)
        self.assertIn("--exact", before_pytest)

    def test_a_pytest_run_that_collects_nothing_fails_the_check(self) -> None:
        run = self.run_tests_bash(uv_exit=5)
        self.assertEqual(run.status, 1, run.output)
        self.assertIn("Failed:", run.output)
        self.assertIn("pytest", run.output.split("Failed:")[1])


class LayoutCheckTest(unittest.TestCase):
    """Any pytest run fails on a test_*.py placed directly in a folder its testpaths search."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        shutil.copy(REPO / "pytest.toml", self.root / "pytest.toml")
        shutil.copy(REPO / "conftest.py", self.root / "conftest.py")
        for folder in ("tools", "features", "scripts"):
            (self.root / folder).mkdir()
        tests = self.root / "tools" / "example" / "tests"
        tests.mkdir(parents=True)
        (tests / "test_ok.py").write_text("def test_ok() -> None:\n    pass\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_pytest(self) -> subprocess.CompletedProcess[str]:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_a_correct_layout_runs_its_tests(self) -> None:
        result = self.run_pytest()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("1 passed", result.stdout)

    def test_a_test_file_outside_a_tests_folder_fails_the_run_and_is_named(self) -> None:
        (self.root / "tools" / "example" / "test_stray.py").write_text(
            "def test_x() -> None:\n    pass\n"
        )
        result = self.run_pytest()
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("tests/ folder", output)
        self.assertIn("tools/example/test_stray.py", output)
