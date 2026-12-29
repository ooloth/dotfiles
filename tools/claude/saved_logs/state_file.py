"""Reads and writes the small JSON files the saved session logs keep.

They are parsed by hand, because a package that is not in uv's cache would stop the hook from starting
offline on a Mac that has only pulled this repo.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import NewType

UnixSeconds = NewType("UnixSeconds", float)


def write_json(path: Path, data: Mapping[str, object]) -> None:
    """Replace a JSON file whole, so a reader never sees part of one. The temporary file is readable
    only by this account, and so is what replaces the file, because failures name projects."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        try:
            json.dump(data, tmp, indent=2)
            tmp.flush()
            os.replace(tmp.name, path)
        except BaseException:
            Path(tmp.name).unlink(missing_ok=True)
            raise


def mapping(value: object) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise TypeError(f"{value!r} is not an object")
    return {str(key): item for key, item in value.items()}


def items(value: object) -> list[object]:
    if not isinstance(value, list):
        raise TypeError(f"{value!r} is not a list")
    return value


def number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{value!r} is not a number")
    if not math.isfinite(value):
        raise ValueError(f"{value!r} is not finite")
    return value


def unix_seconds(value: object) -> UnixSeconds:
    seconds = number(value)
    try:
        datetime.fromtimestamp(seconds)
    except (OverflowError, OSError, ValueError) as error:
        raise ValueError(f"{value!r} is not a time") from error
    return UnixSeconds(seconds)
