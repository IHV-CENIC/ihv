"""Persist local STAC collections and items with catalog audit history."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from common.io.json_helpers import load_json_object_if_exists
from ingestion.catalog.local.audit import LocalCatalogAudit
from ingestion.catalog.local.layout import LocalCatalogLayout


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

    def remove_item(self, item_id: str, collection_id: str) -> bool:
        """Remove one STAC item file and keep the item in its audit history.

        Args:
            item_id: STAC item ID.
            collection_id: Collection that holds the item.

        Returns:
            True when the item existed, False when there was nothing to remove.
        """

        path = self.layout.stac_items_dir / collection_id / f"{item_id}.json"
        previous = load_json_object_if_exists(path)
        if previous is None:
            return False
        path.unlink()
        self.audit.write_record(
            "stac_item",
            item_id,
            "stac_item_deleted",
            {"collection": collection_id, "deleted": True},
            previous_state=previous,
        )
        return True


__all__ = ["LocalStacCatalog"]
