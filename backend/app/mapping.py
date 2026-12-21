"""Look up values in a clinic's patient record through canonical field links.

v1 inserts values exactly as stored: no formatting or transforms (those arrive with mapping
expressions in M4).
"""

import re
from collections.abc import Iterable
from typing import Any

_TOKEN = re.compile(r"([^.\[\]]+)|\[(\d+)\]")


class InvalidPath(ValueError):
    pass


def parse_path(path: str) -> list[str | int]:
    """Split "coverages[0].memberId" into ["coverages", 0, "memberId"]."""
    if not path or path.startswith(".") or path.endswith(".") or ".." in path:
        raise InvalidPath(path)
    parts: list[str | int] = []
    pos = 0
    for match in _TOKEN.finditer(path):
        gap = path[pos : match.start()]
        if gap not in ("", "."):
            raise InvalidPath(path)
        name, index = match.groups()
        parts.append(int(index) if index is not None else name)
        pos = match.end()
    if pos != len(path) or not parts or isinstance(parts[0], int):
        raise InvalidPath(path)
    return parts


def resolve_path(data: Any, path: str) -> Any:
    """Return the value at `path`, or None if any step is missing."""
    current = data
    for part in parse_path(path):
        if isinstance(part, int):
            if not isinstance(current, list) or part >= len(current):
                return None
            current = current[part]
        else:
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
    return current


def canonical_values(data: dict[str, Any], links: Iterable[tuple[str, str]]) -> dict[str, Any]:
    """Map canonical key -> value for each (canonical_key, source_path) link that has a value."""
    values: dict[str, Any] = {}
    for key, path in links:
        value = resolve_path(data, path)
        if value not in (None, ""):
            values[key] = value
    return values
