"""Checks every pytest run in this repo makes, whether `scripts/checks/tests.bash` or a bare
`uv run --locked pytest` starts it. pytest's settings live in pytest.toml.

Its tests: uv run --locked pytest scripts/checks/tests/test_tests_bash.py
"""

from __future__ import annotations

import pytest


def pytest_configure(config: pytest.Config) -> None:
    """Fail the run on a test_*.py placed directly in a folder of a testpath, such as
    tools/<tool>/test_x.py, which breaks the tests/ layout in decision 001.

    The folders come from pytest.toml's testpaths, so they are listed in one place.
    """
    if hasattr(config, "workerinput"):  # a pytest-xdist worker: the main process already checked
        return
    root = config.rootpath
    stray = sorted(
        path.relative_to(root).as_posix()
        for folder in config.getini("testpaths")
        for path in (root / folder).glob("*/test_*.py")
    )
    if stray:
        lines = "\n".join(f"  {path}" for path in stray)
        raise pytest.UsageError(
            f"Tests belong in a tests/ folder beside the code they test:\n{lines}"
        )
