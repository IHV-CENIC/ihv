"""Group listed media objects into sets by their key paths.

Scanners, sorted-set validation, unsorted intake, and report file records share these
rules. A set is the objects below one relative parent path, and its latest modified time
is the newest non-empty timestamp among its members.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TypeVar

GroupItem = TypeVar("GroupItem")

__all__ = ["group_items_by_key", "latest_timestamp", "relative_parent_path"]


def group_items_by_key(
    items: Iterable[GroupItem],
    key_for_item: Callable[[GroupItem], str],
) -> list[tuple[str, list[GroupItem]]]:
    """Group items by a derived string key and return key-sorted groups."""

    groups: dict[str, list[GroupItem]] = {}
    for item in items:
        group_key = key_for_item(item)
        groups.setdefault(group_key, []).append(item)
    return sorted(groups.items(), key=lambda item: item[0])


def latest_timestamp(
    items: Iterable[GroupItem],
    timestamp_for_item: Callable[[GroupItem], str | None],
) -> str | None:
    """Return the newest non-empty ISO-8601-like timestamp string across items."""

    timestamps = (timestamp_for_item(item) for item in items)
    return max((timestamp for timestamp in timestamps if timestamp), default=None)


def relative_parent_path(relative_path: str) -> str:
    """Return a relative path's parent, using an empty string for the current directory.

    Args:
        relative_path: Relative object or report path.

    Returns:
        Normalized parent path, or an empty string for a top-level path.
    """

    parent = str(Path(relative_path).parent)
    return "" if parent == "." else parent
