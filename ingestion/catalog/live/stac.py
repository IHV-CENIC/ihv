"""Own the live STAC component and its pgSTAC persistence operations.

``LiveStacCatalog`` implements the shared component contract. Low-level collection/item reads
and upserts remain public for focused SQL coverage, while audit and JSON helpers stay private.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from ingestion.catalog.live.audit import write_audit as _write_audit
from ingestion.catalog.stac.archive import (
    archive_collection,
    archive_collection_id,
    archived_item,
    check_archive_copy,
)
from common.postgres.json_adapter import json_adapter as _json_adapter


@dataclass(frozen=True)
class LiveStacCatalog:
    """Persist STAC collections and items through pgSTAC.

    Attributes:
        connection: Open psycopg2-compatible connection.
        schema: Trusted live catalog schema name used for audit rows.
    """

    connection: Any
    schema: str

    def save_collections(self, collections: Sequence[Mapping[str, Any]]) -> list[str]:
        """Upsert STAC collections and audit each mutation.

        Args:
            collections: Collection payloads in desired write order.

        Returns:
            Stable pgSTAC collection locations in input order.
        """

        return upsert_stac_collections(self.connection, self.schema, list(collections))

    def save_item(self, item: Mapping[str, Any]) -> str:
        """Upsert one STAC item and append its audit record.

        Args:
            item: STAC item payload containing ``id`` and ``collection``.

        Returns:
            Stable pgSTAC item location.
        """

        return upsert_stac_item(self.connection, self.schema, item)

    def archive_item(
        self, item_id: str, collection_id: str, properties: Mapping[str, Any]
    ) -> bool:
        """Copy one pgSTAC item to its archive collection, then read the copy back.

        The archive collection takes the fields of the live collection when it is new. The
        live item stays as it is.

        Args:
            item_id: STAC item ID.
            collection_id: Live collection that holds the item.
            properties: Properties to add to the copy, such as ``superseded_by``.

        Returns:
            True when the item was copied, False when the live collection has no such item.

        Raises:
            LookupError: If the live collection is missing.
            RuntimeError: If the committed copy does not read back as written.
        """

        return _archive_stac_item(
            self.connection, self.schema, item_id, collection_id, properties
        )

    def remove_item(self, item_id: str, collection_id: str) -> bool:
        """Delete one archived pgSTAC item and keep it as the previous state of its audit row.

        Args:
            item_id: STAC item ID.
            collection_id: Collection that holds the item.

        Returns:
            True when the item existed, False when there was nothing to remove.

        Raises:
            RuntimeError: If the archive collection holds no copy of the item.
        """

        return _delete_stac_item(self.connection, self.schema, item_id, collection_id)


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


def _archive_stac_item(
    connection: Any,
    schema: str,
    item_id: str,
    collection_id: str,
    properties: Mapping[str, Any],
) -> bool:
    """Write the archive copy of one pgSTAC item, and read it back after the commit."""

    archive_id = archive_collection_id(collection_id)
    with connection, connection.cursor() as cursor:
        item = pgstac_item(cursor, item_id, collection_id)
        if item is None:
            return False
        if pgstac_collection(cursor, archive_id) is None:
            source = pgstac_collection(cursor, collection_id)
            if source is None:
                raise LookupError(f"the STAC collection is missing: {collection_id}")
            collection = archive_collection(source)
            cursor.execute(
                "select pgstac.create_collection(%s::jsonb)", (_json_adapter(collection),)
            )
            _write_audit(
                cursor,
                schema,
                "stac_collection",
                archive_id,
                "stac_collection_saved",
                collection,
                None,
            )
        archived = archived_item(item, properties)
        previous = pgstac_item(cursor, item_id, archive_id)
        cursor.execute("select pgstac.upsert_item(%s::jsonb)", (_json_adapter(archived),))
        _write_audit(
            cursor, schema, "stac_item", item_id, "stac_item_archived", archived, previous
        )
    with connection, connection.cursor() as cursor:
        check_archive_copy(pgstac_item(cursor, item_id, archive_id), archived, properties)
    return True


def _delete_stac_item(connection: Any, schema: str, item_id: str, collection_id: str) -> bool:
    """Delete one pgSTAC item in one transaction with its audit row, once it is archived."""

    with connection, connection.cursor() as cursor:
        # pgstac.delete_item reads its tables without a schema name.
        cursor.execute("set local search_path to pgstac, public")
        previous = pgstac_item(cursor, item_id, collection_id)
        if previous is None:
            return False
        if pgstac_item(cursor, item_id, archive_collection_id(collection_id)) is None:
            raise RuntimeError(f"archive the STAC item before its removal: {item_id}")
        cursor.execute("select pgstac.delete_item(%s, %s)", (item_id, collection_id))
        _write_audit(
            cursor,
            schema,
            "stac_item",
            item_id,
            "stac_item_deleted",
            {"collection": collection_id, "deleted": True},
            previous,
        )
    return True


def _pgstac_payload(
    cursor: Any,
    query: str,
    params: tuple[str, ...],
) -> dict[str, Any] | None:
    """Load one pgSTAC JSON cell through a transaction-bound cursor.

    Args:
        cursor: Open database cursor participating in the caller's transaction.
        query: Trusted pgSTAC lookup statement.
        params: Collection or item keys in query order.

    Returns:
        A copied pgSTAC payload, or ``None`` when the row or JSON cell is absent.
    """
    cursor.execute(query, params)
    row = cursor.fetchone()
    return dict(row[0]) if row and row[0] is not None else None


def pgstac_collection(cursor: Any, collection_id: str) -> dict[str, Any] | None:
    """Load an existing pgSTAC collection payload."""

    return _pgstac_payload(
        cursor,
        "select pgstac.get_collection(%s)",
        (collection_id,),
    )


def pgstac_item(
    cursor: Any,
    item_id: str,
    collection_id: str,
) -> dict[str, Any] | None:
    """Load an existing pgSTAC item payload."""

    return _pgstac_payload(
        cursor,
        "select pgstac.get_item(%s, %s)",
        (item_id, collection_id),
    )


__all__ = [
    "LiveStacCatalog",
    "pgstac_collection",
    "pgstac_item",
    "upsert_stac_collections",
    "upsert_stac_item",
]
