"""Own pgSTAC operations for the live map catalog store.

The four pgSTAC operations are public here; shared audit and JSON serialization helpers remain
owned by their focused modules and are private implementation dependencies.
"""

from __future__ import annotations

from typing import Any, Mapping

from map.ingestion.live_catalog_sql import write_audit as _write_audit
from map.ingestion.live_catalog_sql_params import json_adapter as _json_adapter


def upsert_stac_collections(
    connection: Any,
    schema: str,
    collections: list[Mapping[str, Any]],
) -> list[str]:
    """Upsert STAC collections through pgSTAC and audit each collection write."""

    paths = []
    with connection, connection.cursor() as cursor:
        for collection in collections:
            payload = dict(collection)
            collection_id = str(payload["id"])
            previous = pgstac_collection(cursor, collection_id)
            function = "update_collection" if previous is not None else "create_collection"
            cursor.execute(
                f"select pgstac.{function}(%s::jsonb)",
                (_json_adapter(payload),),
            )
            _write_audit(
                cursor,
                schema,
                "stac_collection",
                collection_id,
                "stac_collection_saved",
                payload,
                previous,
            )
            paths.append(f"pgstac.collections/{collection_id}")
    return paths


def upsert_stac_item(connection: Any, schema: str, item: Mapping[str, Any]) -> str:
    """Upsert a STAC item through pgSTAC and append a matching audit entry."""

    payload = dict(item)
    item_id = str(payload["id"])
    collection_id = str(payload["collection"])
    with connection, connection.cursor() as cursor:
        previous = pgstac_item(cursor, item_id, collection_id)
        cursor.execute(
            "select pgstac.upsert_item(%s::jsonb)",
            (_json_adapter(payload),),
        )
        _write_audit(
            cursor,
            schema,
            "stac_item",
            item_id,
            "stac_item_saved",
            payload,
            previous,
        )
    return f"pgstac.items/{collection_id}/{item_id}"


def pgstac_collection(cursor: Any, collection_id: str) -> dict[str, Any] | None:
    """Load an existing pgSTAC collection payload."""

    cursor.execute("select pgstac.get_collection(%s)", (collection_id,))
    row = cursor.fetchone()
    return dict(row[0]) if row and row[0] is not None else None


def pgstac_item(
    cursor: Any,
    item_id: str,
    collection_id: str,
) -> dict[str, Any] | None:
    """Load an existing pgSTAC item payload."""

    cursor.execute("select pgstac.get_item(%s, %s)", (item_id, collection_id))
    row = cursor.fetchone()
    return dict(row[0]) if row and row[0] is not None else None


__all__ = [
    "pgstac_collection",
    "pgstac_item",
    "upsert_stac_collections",
    "upsert_stac_item",
]
