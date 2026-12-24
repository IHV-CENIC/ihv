"""Build and check the archive copies of superseded STAC items.

A promoted rerun replaces the STAC item of each earlier map of its set. The earlier item moves
to the archive collection ``<collection>-superseded``, with ``superseded_by`` and
``superseded_at`` in its properties. Both catalog backends write the archive copy and read it
back before they remove the live item. The public map leaves out each item with
``superseded_by``.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

ARCHIVE_COLLECTION_SUFFIX = "-superseded"


def archive_collection_id(collection_id: str) -> str:
    """Return the ID of the archive collection of one live collection."""

    return f"{collection_id}{ARCHIVE_COLLECTION_SUFFIX}"


def archive_collection(source: Mapping[str, Any]) -> dict[str, Any]:
    """Return the archive collection of a live collection, with the same fields.

    The copy keeps the extent, license, and summaries, and takes a new ID, title, and
    description. It has no links, because the links of the source name the live collection.
    """

    collection = copy.deepcopy(dict(source))
    title = str(source.get("title") or source["id"])
    collection.update(
        id=archive_collection_id(str(source["id"])),
        title=f"{title} (superseded)",
        description=f"Archive copies of the {title} items that a promoted rerun replaced.",
        links=[],
    )
    return collection


def archived_item(item: Mapping[str, Any], properties: Mapping[str, Any]) -> dict[str, Any]:
    """Return the archive copy of a live STAC item with the given properties added."""

    archived = copy.deepcopy(dict(item))
    archived["collection"] = archive_collection_id(str(item["collection"]))
    archived["properties"] = {**dict(item.get("properties") or {}), **properties}
    return archived


def check_archive_copy(
    readback: Mapping[str, Any] | None,
    expected: Mapping[str, Any],
    properties: Mapping[str, Any],
) -> None:
    """Check that an archive copy reads back with its ID, collection, properties, and assets.

    Args:
        readback: The archive item as the catalog returns it, or None when it is missing.
        expected: The archive item as we wrote it.
        properties: The archive properties, such as ``superseded_by``.

    Raises:
        RuntimeError: If the copy is missing or differs from what we wrote.
    """

    where = f"{expected['collection']}/{expected['id']}"
    if readback is None:
        raise RuntimeError(f"the archive copy does not read back: {where}")
    found = dict(readback.get("properties") or {})
    if (
        readback.get("id") != expected["id"]
        or readback.get("collection") != expected["collection"]
        or any(found.get(name) != value for name, value in properties.items())
        or set(dict(readback.get("assets") or {})) != set(dict(expected.get("assets") or {}))
    ):
        raise RuntimeError(f"the archive copy reads back changed: {where}")


__all__ = [
    "ARCHIVE_COLLECTION_SUFFIX",
    "archive_collection",
    "archive_collection_id",
    "archived_item",
    "check_archive_copy",
]
