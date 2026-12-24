"""Persist local STAC collections and items with catalog audit history."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from common.io.json_helpers import load_json_object_if_exists
from ingestion.catalog.local.audit import LocalCatalogAudit
from ingestion.catalog.local.layout import LocalCatalogLayout
from ingestion.catalog.stac.archive import (
    archive_collection,
    archive_collection_id,
    archived_item,
    check_archive_copy,
)


@dataclass(frozen=True)
class LocalStacCatalog:
    """Persist filesystem STAC snapshots independently of dataset lifecycle writes.

    Attributes:
        layout: Directory contract locating the STAC snapshot records.
        audit: Direct audit owner for STAC mutations.
    """

    layout: LocalCatalogLayout
    audit: LocalCatalogAudit

    def save_collections(self, collections: Sequence[Mapping[str, Any]]) -> list[Path]:
        """Persist STAC collections and audit each previous-state-aware write.

        Args:
            collections: Collection payloads containing stable ``id`` values.

        Returns:
            Paths to the persisted collection files in input order.
        """

        return [
            self.audit.write_record_json(
                self.layout.stac_collections_dir / f"{collection['id']}.json",
                collection,
                record_type="stac_collection",
                record_id=str(collection["id"]),
                action="stac_collection_saved",
            )
            for collection in collections
        ]

    def save_item(self, item: Mapping[str, Any]) -> Path:
        """Persist one STAC item and append its audit history.

        Args:
            item: STAC item payload containing ``id`` and ``collection``.

        Returns:
            Path to the persisted item file.
        """

        collection_id = str(item["collection"])
        return self.audit.write_record_json(
            self.layout.stac_items_dir / collection_id / f"{item['id']}.json",
            item,
            record_type="stac_item",
            record_id=str(item["id"]),
            action="stac_item_saved",
        )

    def archive_item(
        self, item_id: str, collection_id: str, properties: Mapping[str, Any]
    ) -> bool:
        """Copy one STAC item file to its archive collection, then read the copy back.

        Args:
            item_id: STAC item ID.
            collection_id: Live collection that holds the item.
            properties: Properties to add to the copy, such as ``superseded_by``.

        Returns:
            True when the item was copied, False when the live collection has no such item.

        Raises:
            LookupError: If the live collection is missing.
            RuntimeError: If the copy does not read back as written.
        """

        item = load_json_object_if_exists(self._item_path(collection_id, item_id))
        if item is None:
            return False
        archive_id = archive_collection_id(collection_id)
        if not (self.layout.stac_collections_dir / f"{archive_id}.json").exists():
            source = load_json_object_if_exists(
                self.layout.stac_collections_dir / f"{collection_id}.json"
            )
            if source is None:
                raise LookupError(f"the STAC collection is missing: {collection_id}")
            self.save_collections([archive_collection(source)])
        archived = archived_item(item, properties)
        path = self.audit.write_record_json(
            self._item_path(archive_id, item_id),
            archived,
            record_type="stac_item",
            record_id=item_id,
            action="stac_item_archived",
        )
        check_archive_copy(load_json_object_if_exists(path), archived, properties)
        return True

    def remove_item(self, item_id: str, collection_id: str) -> bool:
        """Remove one archived STAC item file and keep the item in its audit history.

        Args:
            item_id: STAC item ID.
            collection_id: Collection that holds the item.

        Returns:
            True when the item existed, False when there was nothing to remove.

        Raises:
            RuntimeError: If the archive collection holds no copy of the item.
        """

        path = self._item_path(collection_id, item_id)
        previous = load_json_object_if_exists(path)
        if previous is None:
            return False
        if not self._item_path(archive_collection_id(collection_id), item_id).is_file():
            raise RuntimeError(f"archive the STAC item before its removal: {item_id}")
        path.unlink()
        self.audit.write_record(
            "stac_item",
            item_id,
            "stac_item_deleted",
            {"collection": collection_id, "deleted": True},
            previous_state=previous,
        )
        return True

    def _item_path(self, collection_id: str, item_id: str) -> Path:
        """Return the file of one STAC item."""

        return self.layout.stac_items_dir / collection_id / f"{item_id}.json"


__all__ = ["LocalStacCatalog"]
