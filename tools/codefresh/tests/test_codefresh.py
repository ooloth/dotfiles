#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Tests for tools/codefresh/bin/codefresh, which runs the Codefresh CLI from its Docker image.

Run with: uv run tools/codefresh/tests/test_codefresh.py

Each test runs the wrapper under /bin/bash (bash 3.2 on a Mac) with a throwaway HOME and a `docker`
stub on PATH.
The stub answers `docker info` so the wrapper thinks Docker is running, and records the arguments
of its last other call separated by NUL bytes, so no test starts a container. It exits with
DOCKER_EXIT, which stands in for the container's exit code. With DOCKER_MODE=wait it instead waits
for a signal and records which one arrived.
"""

from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
WRAPPER = REPO / "tools" / "codefresh" / "bin" / "codefresh"

DOCKER_STUB = """#!/bin/bash
[[ "${1:-}" == info ]] && exit 0
printf '%s\\0' "$@" > "${DOCKER_LOG}"
if [[ "${DOCKER_MODE:-}" == wait ]]; then
  trap 'echo TERM > "${DOCKER_SIGNAL}"; exit 143' TERM
  trap 'echo HUP > "${DOCKER_SIGNAL}"; exit 129' HUP
  trap 'echo INT > "${DOCKER_SIGNAL}"; exit 130' INT
  echo ready > "${DOCKER_SIGNAL}"
  for _ in $(seq 1 100); do sleep 0.1; done
  echo none > "${DOCKER_SIGNAL}"
  exit 0
fi
exit "${DOCKER_EXIT:-0}"
"""

FAILING_READLINK = """#!/bin/bash
exit 1
"""

STOPPED = "codefresh: stopped `logs`"
KILLED = "codefresh: `logs` was killed (exit 137)"


def write_executable(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


class Wrapper(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._stubs_dir = tempfile.TemporaryDirectory()
        stubs = Path(cls._stubs_dir.name).resolve()
        write_executable(stubs / "docker", DOCKER_STUB)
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
        (self.repo / "spec.yaml").write_text("version: '1.0'\n")

    def env(self, cwd: Path, docker_exit: int = 0, **extra: str) -> dict[str, str]:
        env = {
            "HOME": str(self.home),
            "PATH": f"{self.stubs}:/usr/bin:/bin",
            "PWD": str(cwd),
            "TZ": "UTC",
            "DOCKER_LOG": str(self.root / "docker.log"),
            "DOCKER_EXIT": str(docker_exit),
        }
        env.update(extra)
        return env

    def run_wrapper(
        self, cwd: Path, *args: str, docker_exit: int = 0, **extra: str
    ) -> subprocess.CompletedProcess[str]:
        """Run the wrapper from `cwd`, with the container exiting `docker_exit`."""
        return subprocess.run(
            ["/bin/bash", str(WRAPPER), *args],
            cwd=cwd,
            env=self.env(cwd, docker_exit, **extra),
            capture_output=True,
            text=True,
            check=False,
        )

    def recorded_args(self) -> list[str]:
        return (self.root / "docker.log").read_text().split("\0")[:-1]

    def docker_args(self, cwd: Path, *args: str) -> list[str]:
        """Run the wrapper from `cwd` and return the arguments it passed to `docker`."""
        result = self.run_wrapper(cwd, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.recorded_args()

    def volumes(self, args: list[str]) -> list[str]:
        return [args[i + 1] for i, arg in enumerate(args) if arg == "--volume"]

    def cli_args(self, args: list[str]) -> list[str]:
        """The arguments after the image name: what runs inside the container."""
        return args[args.index("codefresh/cli") + 1 :]

    def assert_mounts_only_the_config(self, args: list[str]) -> None:
        self.assertEqual(self.volumes(args), [f"{self.home}/.cfconfig:/root/.cfconfig:ro"])
        self.assertNotIn("--workdir", args)

    def assert_mounts_as_working_folder(self, args: list[str], folder: Path) -> None:
        self.assertIn(f"{folder}:{folder}:ro", self.volumes(args))
        self.assertEqual(args[args.index("--workdir") + 1], str(folder))

    # The mount of the current folder

    def test_from_home_or_above_mounts_only_the_config_even_with_a_file_argument(self) -> None:
        (self.home / "spec.yaml").write_text("x\n")
        (self.root / "spec.yaml").write_text("x\n")
        for cwd in (self.home, self.root, Path("/")):
            with self.subTest(cwd=cwd):
                self.assert_mounts_only_the_config(
                    self.docker_args(cwd, "run", "--yaml", "spec.yaml")
                )

    def test_from_a_symlink_to_home_mounts_only_the_config(self) -> None:
        link = self.root / "link"
        link.symlink_to(self.home)
        (self.home / "spec.yaml").write_text("x\n")
        self.assert_mounts_only_the_config(self.docker_args(link, "run", "--yaml", "spec.yaml"))

    def test_from_a_differently_cased_home_mounts_only_the_config(self) -> None:
        upper = Path(str(self.home).upper())
        if not upper.exists() or not os.path.samefile(upper, self.home):
            self.skipTest("this disk is case-sensitive")
        (self.home / "spec.yaml").write_text("x\n")
        self.assert_mounts_only_the_config(self.docker_args(upper, "run", "--yaml", "spec.yaml"))

    def test_from_a_folder_whose_name_starts_like_home_or_like_a_prefix_of_it_mounts_it(
        self,
    ) -> None:
        for name in ("home2", "hom"):
            with self.subTest(name=name):
                folder = self.root / name
                folder.mkdir()
                (folder / "spec.yaml").write_text("x\n")
                args = self.docker_args(folder, "run", "--yaml", "spec.yaml")
                self.assert_mounts_as_working_folder(args, folder)

    def test_from_a_repo_a_file_argument_mounts_it_read_only_as_the_working_folder(self) -> None:
        for args in (["run", "--yaml", "spec.yaml"], ["run", "--yaml=spec.yaml"]):
            with self.subTest(args=args):
                self.assert_mounts_as_working_folder(self.docker_args(self.repo, *args), self.repo)

    def test_from_a_repo_a_call_that_names_no_local_path_mounts_only_the_config(self) -> None:
        for args in (["get", "builds"], ["logs", "build-1"], ["version"]):
            with self.subTest(args=args):
                self.assert_mounts_only_the_config(self.docker_args(self.repo, *args))

    # The time limit on `logs`

    def test_logs_runs_under_a_ninety_second_limit_inside_the_container(self) -> None:
        for args in (
            ["logs", "build-1"],
            ["--insecure", "logs", "build-1"],
            ["--cfconfig", "other", "logs", "build-1"],
        ):
            with self.subTest(args=args):
                docker = self.docker_args(self.repo, *args)
                self.assertIn("--init", docker)
                self.assertIn("--tty", docker)
                self.assertEqual(docker[docker.index("--entrypoint") + 1], "timeout")
                self.assertEqual(
                    self.cli_args(docker), ["-s", "ALRM", "-k", "10", "90", "codefresh", *args]
                )

    def test_logs_that_follows_a_build_runs_under_a_one_hour_limit(self) -> None:
        for args in (["logs", "-f", "build-1"], ["logs", "build-1", "-f"]):
            with self.subTest(args=args):
                docker = self.docker_args(self.repo, *args)
                self.assertEqual(
                    self.cli_args(docker), ["-s", "ALRM", "-k", "10", "3600", "codefresh", *args]
                )

    def test_other_subcommands_run_with_no_limit_and_no_terminal_when_output_is_captured(
        self,
    ) -> None:
        for args in (["get", "builds"], ["get", "pipelines", "logs"]):
            with self.subTest(args=args):
                docker = self.docker_args(self.repo, *args)
                self.assertNotIn("--tty", docker)
                self.assertNotIn("--init", docker)
                self.assertNotIn("--entrypoint", docker)
                self.assertEqual(self.cli_args(docker), args)

    # What the caller sees when `logs` ends

    def test_logs_stopped_by_its_limit_says_so_and_keeps_the_exit_code(self) -> None:
        for args, seconds in ((["logs", "build-1"], 90), (["logs", "-f", "build-1"], 3600)):
            for code in (142, 124):
                with self.subTest(args=args, code=code):
                    result = self.run_wrapper(self.repo, *args, docker_exit=code)
                    self.assertEqual(result.returncode, code)
                    self.assertIn(STOPPED, result.stderr)
                    self.assertIn(f"after {seconds} s", result.stderr)

    def test_logs_killed_after_its_limit_says_so_and_keeps_the_exit_code(self) -> None:
        result = self.run_wrapper(self.repo, "logs", "build-1", docker_exit=137)
        self.assertEqual(result.returncode, 137)
        self.assertIn(KILLED, result.stderr)

    def test_logs_that_ends_otherwise_prints_nothing_extra(self) -> None:
        for code in (0, 1, 143):
            with self.subTest(code=code):
                result = self.run_wrapper(self.repo, "logs", "build-1", docker_exit=code)
                self.assertEqual(result.returncode, code)
                self.assertEqual(result.stderr, "")

    def test_other_subcommands_keep_the_exit_code_and_print_nothing_extra(self) -> None:
        for code in (3, 142):
            with self.subTest(code=code):
                result = self.run_wrapper(self.repo, "get", "builds", docker_exit=code)
                self.assertEqual(result.returncode, code)
                self.assertEqual(result.stderr, "")

    def test_logs_stopped_by_its_limit_keeps_the_exit_code_when_stderr_is_closed(self) -> None:
        result = subprocess.run(
            ["/bin/bash", "-c", 'exec 2>&-; exec /bin/bash "$0" logs build-1', str(WRAPPER)],
            cwd=self.repo,
            env=self.env(self.repo, docker_exit=142),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 142)

    # Stopping the wrapper

    def test_a_stop_signal_to_the_wrapper_reaches_docker_as_term(self) -> None:
        signal_file = self.root / "signal"
        for sent in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            with self.subTest(signal=sent.name):
                signal_file.unlink(missing_ok=True)
                wrapper = subprocess.Popen(
                    ["/bin/bash", str(WRAPPER), "logs", "build-1"],
                    cwd=self.repo,
                    env=self.env(self.repo, DOCKER_MODE="wait", DOCKER_SIGNAL=str(signal_file)),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
                )
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and not signal_file.exists():
                    time.sleep(0.05)
                self.assertTrue(signal_file.exists(), "the docker stub never started")
                wrapper.send_signal(sent)
                self.assertEqual(wrapper.wait(timeout=5), 143)
                self.assertEqual(signal_file.read_text().strip(), "TERM")

    # The time zone

    def test_a_failing_readlink_with_no_tz_still_runs_docker(self) -> None:
        readlink_dir = self.root / "readlink-stub"
        readlink_dir.mkdir()
        write_executable(readlink_dir / "readlink", FAILING_READLINK)
        env = self.env(self.repo, PATH=f"{readlink_dir}:{self.stubs}:/usr/bin:/bin")
        del env["TZ"]
        result = subprocess.run(
            ["/bin/bash", str(WRAPPER), "get", "builds"],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("TZ=", self.recorded_args())


if __name__ == "__main__":
    unittest.main()
