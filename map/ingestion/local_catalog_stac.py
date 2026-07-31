"""Persist local STAC collections and items with catalog audit history."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.catalog_audit import LocalCatalogAudit
from scripts.json_helpers import load_json_object_if_exists, write_json


@dataclass(frozen=True)
class LocalStacCatalog:
    """Persist filesystem STAC snapshots independently of dataset lifecycle writes.

    Attributes:
        root: Filesystem catalog root.
        audit: Direct audit owner for STAC mutations.
    """

    root: Path
    audit: LocalCatalogAudit

    @property
    def collections_dir(self) -> Path:
        """Return the local STAC collections directory."""

        return self.root / "catalog" / "stac" / "collections"

    @property
    def items_dir(self) -> Path:
        """Return the local STAC items directory."""

        return self.root / "catalog" / "stac" / "items"

    def save_collections(self, collections: Sequence[Mapping[str, Any]]) -> list[Path]:
        """Persist STAC collections and audit each previous-state-aware write.

        Args:
            collections: Collection payloads containing stable ``id`` values.

        Returns:
            Paths to the persisted collection files in input order.
        """

        paths = []
        for collection in collections:
            path = self.collections_dir / f"{collection['id']}.json"
            payload = dict(collection)
            previous = load_json_object_if_exists(path)
            write_json(path, collection, create_parents=True, sort_keys=True)
            self.audit.write_record(
                "stac_collection",
                str(collection["id"]),
                "stac_collection_saved",
                payload,
                previous_state=previous,
            )
            paths.append(path)
        return paths

    def save_item(self, item: Mapping[str, Any]) -> Path:
        """Persist one STAC item and append its audit history.

        Args:
            item: STAC item payload containing ``id`` and ``collection``.

        Returns:
            Path to the persisted item file.
        """

        collection_id = str(item["collection"])
        path = self.items_dir / collection_id / f"{item['id']}.json"
        payload = dict(item)
        previous = load_json_object_if_exists(path)
        write_json(path, payload, create_parents=True, sort_keys=True)
        self.audit.write_record(
            "stac_item",
            str(item["id"]),
            "stac_item_saved",
            payload,
            previous_state=previous,
        )
        return path


__all__ = ["LocalStacCatalog"]
