"""A temporary home with a live log folder, for the tests of the saved session logs."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOL))
from saved_logs import copying as COPYING  # noqa: E402
from saved_logs import last_save as LAST  # noqa: E402

SESSION = "-Users-alice-Repos-app/00000000-0000-4000-8000-000000000001"
WAIT_LIMIT_S = 20


@contextmanager
def no_note(_step: str) -> Generator[None]:
    yield


class Home:
    """Each write gets a later modified time than the last, as real writes do, without waiting for
    the clock."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.paths = LAST.LogPaths.under(root)
        self.paths.live.mkdir(parents=True)
        self.clock_ns = 1_798_560_208_000_000_000

    def write(self, name: str, content: bytes) -> Path:
        path = self.paths.live / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        self.clock_ns += 1_000_000_007
        os.utime(path, ns=(self.clock_ns, self.clock_ns))
        return path

    def save(
        self, last: LAST.LastSave | None = None, ended: tuple[str, ...] = ()
    ) -> LAST.CompletedSave:
        names = frozenset(LAST.LogName(name) for name in ended)
        return [*COPYING.save_logs(self.paths, last or LAST.NoSaveYet(), names, no_note)][-1]

    def saved(self, name: str) -> Path:
        return self.paths.saved / name

    def saved_versions(self, name: str) -> list[bytes]:
        folder = self.saved(name).parent
        return [path.read_bytes() for path in folder.glob(f"{Path(name).name}*")]

    def saved_files(self) -> dict[str, tuple[bytes, int]]:
        return {
            str(path.relative_to(self.paths.saved)): (path.read_bytes(), path.stat().st_mtime_ns)
            for path in self.paths.saved.rglob("*")
            if path.is_file()
        }

    def block(self, project: str) -> None:
        """Put a file where the project's saved folder belongs, which fails for any account."""
        self.paths.saved.mkdir(parents=True, exist_ok=True)
        (self.paths.saved / project).write_bytes(b"in the way")


class HomeTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Home(Path(tmp.name).resolve())


def wait_until(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_LIMIT_S
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"gave up waiting until {what}")
        time.sleep(0.02)
