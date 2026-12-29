"""Reads and writes the small JSON files the saved session logs keep."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import NewType

UnixSeconds = NewType("UnixSeconds", float)


def write_json(path: Path, data: Mapping[str, object]) -> None:
    """Replace a JSON file whole, so a reader never sees part of one. The temporary file is readable
    only by this account, and so is what replaces the file, because failures name projects."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        json.dump(data, tmp, indent=2)
    os.replace(tmp.name, path)


def mapping(value: object) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise TypeError(f"{value!r} is not an object")
    return {str(key): item for key, item in value.items()}


def mappings(value: object) -> list[Mapping[str, object]]:
    if not isinstance(value, list):
        raise TypeError(f"{value!r} is not a list")
    return [mapping(item) for item in value]


def number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{value!r} is not a number")
    return value


def unix_seconds(value: object) -> UnixSeconds:
    return UnixSeconds(number(value))
