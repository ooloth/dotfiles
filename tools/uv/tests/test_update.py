#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""Tests for tools/uv/update.bash, which updates uv and installs the Python the repo pins.

Run with: uv run tools/uv/tests/test_update.py

Each test runs the script under macOS's own bash with a `uv` stub first on PATH. The stub logs
every call, reports a fixed version, and fails `uv self update` or `uv python install` when the test
asks it to. No test reaches the network or the real uv.
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent

UV_STUB = """#!/bin/bash
echo "$*" >> "${UV_LOG}"
case "$1" in
  --version) echo "uv 0.13.10 (Homebrew 2026-12-01)" ;;
  self | python) [[ " ${FAIL_UV:-} " != *" $1 "* ]] || { echo "no network" >&2; exit 1; } ;;
  *) echo "unexpected uv call: $*" >&2; exit 2 ;;
esac
"""


@dataclass(frozen=True)
class Run:
    status: int
    output: str
    uv: list[str]


def run_update(root: Path, failing: frozenset[str] = frozenset()) -> Run:
    """Run update.bash with a uv stub whose subcommands named in `failing` exit 1."""
    stubs = root / "stubs"
    stubs.mkdir()
    uv = stubs / "uv"
    uv.write_text(UV_STUB)
    uv.chmod(0o755)
    log = root / "uv.log"
    log.write_text("")
    env = {
        "HOME": str(root),
        "PATH": f"{stubs}:/usr/bin:/bin",
        "COMPUTER": "air",
        "UV_LOG": str(log),
        "FAIL_UV": " ".join(sorted(failing)),
    }
    result = subprocess.run(
        ["/bin/bash", str(REPO / "tools" / "uv" / "update.bash")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    calls = [line for line in log.read_text().splitlines() if line]
    return Run(result.returncode, result.stdout + result.stderr, calls)


class UpdateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_installs_the_python_this_checkout_pins_after_updating_uv(self) -> None:
        run = run_update(self.root)
        self.assertEqual(run.status, 0, run.output)
        self.assertIn("self update", run.uv)
        self.assertEqual(run.uv[-1], f"python install --upgrade --project {REPO}")

    def test_fails_when_the_python_install_fails(self) -> None:
        run = run_update(self.root, failing=frozenset({"python"}))
        self.assertNotEqual(run.status, 0, run.output)
        self.assertIn("no network", run.output)

    def test_installs_the_python_even_when_updating_uv_fails(self) -> None:
        run = run_update(self.root, failing=frozenset({"self"}))
        self.assertNotEqual(run.status, 0, run.output)
        self.assertEqual(run.uv[-1], f"python install --upgrade --project {REPO}")


if __name__ == "__main__":
    unittest.main()
