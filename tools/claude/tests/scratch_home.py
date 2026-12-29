"""What a test needs to run one of these scripts through uv in a home folder of its own."""

from __future__ import annotations

import functools
import subprocess


@functools.cache
def uv_env() -> dict[str, str]:
    """uv finds its Pythons and its cache under the home folder unless told where they are
    (https://docs.astral.sh/uv/reference/storage/, read 2026-12-29)."""

    def uv(*args: str) -> str:
        done = subprocess.run(["uv", *args], capture_output=True, text=True, check=True)
        return done.stdout.strip()

    return {"UV_PYTHON_INSTALL_DIR": uv("python", "dir"), "UV_CACHE_DIR": uv("cache", "dir")}
