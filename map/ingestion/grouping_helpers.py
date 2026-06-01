"""Shared grouping helpers for map-ingestion collection pipelines."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

GroupItem = TypeVar("GroupItem")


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
