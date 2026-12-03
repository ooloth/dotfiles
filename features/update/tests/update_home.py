"""A throwaway HOME that `u` (features/update/tools.bash) can run in, for test_preflight.py and
test_tools.py.

The HOME holds a repo at ~/Repos/ooloth/dotfiles, the install path in utils.bash. The repo links in
the real tools.bash, preflight.bash and bash utils. The other scripts a full `u` always runs, such
as mode.bash and the final check, are stubs that pass. Each test file adds its own fake tools and
its own stubs on PATH, such as `curl` for preflight's network check.

PATH holds only the stub folder and the system folders, so every script, nested ones included, runs
under macOS's own bash 3.2, the way CI does.
"""

from __future__ import annotations

import os
import subprocess
import time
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

SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"


@dataclass(frozen=True)
class Finished:
    status: int
    output: str
    seconds: float


class UpdateHome:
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
        self.bin = root / "bin"
        self.bin.mkdir()

    def stub(self, name: str, body: str) -> None:
        """Put a `/bin/sh` script named `name` on PATH, ahead of the real command."""
        stub = self.bin / name
        stub.write_text("#!/bin/sh\n" + body)
        stub.chmod(0o755)

    def run(self, script: str, *args: str) -> Finished:
        env = {**os.environ, "HOME": str(self.home), "PATH": f"{self.bin}:{SYSTEM_PATH}"}
        start = time.monotonic()
        result = subprocess.run(
            ["/bin/bash", str(self.repo / script), *args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        return Finished(
            status=result.returncode,
            output=result.stdout + result.stderr,
            seconds=time.monotonic() - start,
        )
