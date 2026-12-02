#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Tests for tools/codefresh/bin/codefresh, which runs the Codefresh CLI from its Docker image.

Run with: uv run tools/codefresh/tests/test_codefresh.py

Each test runs the wrapper under /bin/bash (bash 3.2 on a Mac) with a throwaway HOME and a `docker`
stub on PATH.
The stub answers `docker info` so the wrapper thinks Docker is running, records the arguments of
every other call separated by NUL bytes, so no test starts a container, and exits with DOCKER_EXIT,
which stands in for the container's exit code.
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
WRAPPER = REPO / "tools" / "codefresh" / "bin" / "codefresh"

DOCKER_STUB = """#!/bin/bash
[[ "${1:-}" == info ]] && exit 0
printf '%s\\0' "$@" > "${DOCKER_LOG}"
exit "${DOCKER_EXIT:-0}"
"""


class Wrapper(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._stubs_dir = tempfile.TemporaryDirectory()
        stubs = Path(cls._stubs_dir.name).resolve()
        docker = stubs / "docker"
        docker.write_text(DOCKER_STUB)
        docker.chmod(0o755)
        stubs.chmod(0o555)
        cls.stubs = stubs

    @classmethod
    def tearDownClass(cls) -> None:
        cls.stubs.chmod(0o755)
        cls._stubs_dir.cleanup()

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        self.repo = self.home / "Repos" / "example-repo"
        self.repo.mkdir(parents=True)

    def run_wrapper(
        self, cwd: Path, *args: str, docker_exit: int = 0
    ) -> subprocess.CompletedProcess[str]:
        """Run the wrapper from `cwd`, with the container exiting `docker_exit`."""
        env = {
            "HOME": str(self.home),
            "PATH": f"{self.stubs}:/usr/bin:/bin",
            "PWD": str(cwd),
            "TZ": "UTC",
            "DOCKER_LOG": str(self.root / "docker.log"),
            "DOCKER_EXIT": str(docker_exit),
        }
        return subprocess.run(
            ["/bin/bash", str(WRAPPER), *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def docker_args(self, cwd: Path, *args: str) -> list[str]:
        """Run the wrapper from `cwd` and return the arguments it passed to `docker`."""
        result = self.run_wrapper(cwd, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return (self.root / "docker.log").read_text().split("\0")[:-1]

    def volumes(self, args: list[str]) -> list[str]:
        return [args[i + 1] for i, arg in enumerate(args) if arg == "--volume"]

    def cli_args(self, args: list[str]) -> list[str]:
        """The arguments after the image name: what runs inside the container."""
        return args[args.index("codefresh/cli") + 1 :]

    # The mount of the current folder

    def test_from_home_mounts_only_the_config(self) -> None:
        args = self.docker_args(self.home, "version")
        self.assertEqual(self.volumes(args), [f"{self.home}/.cfconfig:/root/.cfconfig:ro"])
        self.assertNotIn("--workdir", args)

    def test_from_the_folder_above_home_mounts_only_the_config(self) -> None:
        args = self.docker_args(self.root, "version")
        self.assertEqual(self.volumes(args), [f"{self.home}/.cfconfig:/root/.cfconfig:ro"])
        self.assertNotIn("--workdir", args)

    def test_from_the_root_folder_mounts_only_the_config(self) -> None:
        args = self.docker_args(Path("/"), "version")
        self.assertEqual(self.volumes(args), [f"{self.home}/.cfconfig:/root/.cfconfig:ro"])
        self.assertNotIn("--workdir", args)

    def test_from_a_folder_beside_home_whose_name_starts_like_it_mounts_it(self) -> None:
        beside = self.root / "home2"
        beside.mkdir()
        args = self.docker_args(beside, "version")
        self.assertIn(f"{beside}:{beside}:ro", self.volumes(args))
        self.assertEqual(args[args.index("--workdir") + 1], str(beside))

    def test_from_a_repo_inside_home_mounts_it_read_only_as_the_working_folder(self) -> None:
        args = self.docker_args(self.repo, "version")
        self.assertIn(f"{self.repo}:{self.repo}:ro", self.volumes(args))
        self.assertEqual(args[args.index("--workdir") + 1], str(self.repo))

    # The time limit on `logs`

    def test_logs_runs_under_a_two_minute_limit_inside_the_container(self) -> None:
        args = self.docker_args(self.repo, "logs", "build-1")
        self.assertIn("--init", args)
        self.assertEqual(args[args.index("--entrypoint") + 1], "timeout")
        self.assertEqual(
            self.cli_args(args), ["-s", "ALRM", "-k", "10", "120", "codefresh", "logs", "build-1"]
        )

    def test_logs_that_follows_a_build_runs_under_a_one_hour_limit(self) -> None:
        for args in (["logs", "-f", "build-1"], ["logs", "build-1", "-f"]):
            with self.subTest(args=args):
                docker = self.docker_args(self.repo, *args)
                self.assertEqual(
                    self.cli_args(docker), ["-s", "ALRM", "-k", "10", "3600", "codefresh", *args]
                )

    # What the caller sees when the limit stops `logs`

    def test_logs_stopped_by_its_limit_says_so_and_keeps_the_exit_code(self) -> None:
        for args, seconds in ((["logs", "build-1"], 120), (["logs", "-f", "build-1"], 3600)):
            with self.subTest(args=args):
                result = self.run_wrapper(self.repo, *args, docker_exit=142)
                self.assertEqual(result.returncode, 142)
                self.assertIn(f"codefresh: stopped `logs` after {seconds} s", result.stderr)

    def test_logs_that_fails_otherwise_prints_nothing_extra(self) -> None:
        result = self.run_wrapper(self.repo, "logs", "build-1", docker_exit=1)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "")

    def test_other_subcommands_run_with_no_limit(self) -> None:
        args = self.docker_args(self.repo, "get", "builds")
        self.assertNotIn("--init", args)
        self.assertNotIn("--entrypoint", args)
        self.assertEqual(self.cli_args(args), ["get", "builds"])


if __name__ == "__main__":
    unittest.main()
