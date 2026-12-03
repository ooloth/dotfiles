"""Fixtures for the worker scripts' tests: the fake `rex` and `claude`, and an environment whose
HOME is a temporary folder."""

import json
import os
import stat
import sys
from pathlib import Path

import pytest

# The scripts and these helpers import each other by bare name from this folder, which pytest's
# importlib mode doesn't put on the path
sys.path.insert(0, str(Path(__file__).parent))

from worker_fakes import FAKE_CLAUDE, FAKE_REX, ORCHESTRATOR_SESSION, write_own_modes  # noqa: E402


@pytest.fixture(scope="module")
def stubs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("bin")
    for name, body in (("rex", FAKE_REX), ("claude", FAKE_CLAUDE)):
        path = folder / name
        path.write_text(body)
        path.chmod(0o755)
    folder.chmod(stat.S_IRUSR | stat.S_IXUSR)
    return folder


@pytest.fixture
def env(tmp_path: Path, stubs: Path) -> dict[str, str]:
    home = tmp_path / "home"
    home.mkdir()
    write_own_modes(home, "auto")
    return {
        **os.environ,
        "PATH": f"{stubs}:{os.environ['PATH']}",
        "HOME": str(home),
        "REX_LOG": str(tmp_path / "rex.log"),
        "CLAUDE_CODE_SESSION_ID": ORCHESTRATOR_SESSION,
        "CLAUDE_AGENTS": json.dumps([{"sessionId": ORCHESTRATOR_SESSION, "name": "lead-7"}]),
    }
