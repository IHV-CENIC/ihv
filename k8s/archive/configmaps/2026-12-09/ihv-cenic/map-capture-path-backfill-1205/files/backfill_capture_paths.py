"""Add the approved source capture path to each completed Big survey product.

Usage: python3 -B backfill_capture_paths.py JOURNAL [--write]

The survey journal keeps the approved source selection of each product. Its capture path is a
LineString. Without --write the script reads the live catalog and reports what it would change.
With --write it saves each changed row through the normal catalog writer, which also refreshes
the side table, the audit log, and the STAC item. A second run changes nothing.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ingestion.catalog.catalog_backends import catalog_store_from_settings
from ingestion.workflows.pipeline import register_dataset


def planned_paths(journal: Mapping[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """Return the survey version, product ID, and capture path of each completed product."""

    rows = []
    for version, item in sorted(journal["products"].items()):
        if item.get("state") != "completed":
            continue
        dataset_id = str(item["map_readback"]["dataset_id"])
        selection = item["entry"]["source_family_selection"]
        path = selection["capture_geometry"]["capture_path"]
        if path.get("type") != "LineString" or len(path.get("coordinates") or []) < 2:
            raise ValueError(f"{dataset_id}: the approved capture path is not a LineString")
        rows.append((version, dataset_id, dict(path)))
    return rows


def backfill(journal: Mapping[str, Any], store: Any, *, write: bool) -> list[dict[str, Any]]:
    """Add each missing capture path. Stop on the first row that does not match its survey."""

    report = []
    for version, dataset_id, path in planned_paths(journal):
        data = store.dataset_queries.load(dataset_id).to_dict()
        survey = (data.get("processing_metadata") or {}).get("survey_area") or {}
        if data.get("asset_class") != "derived_raster" or survey.get("version") != version:
            raise ValueError(f"{dataset_id}: the catalog row is not survey version {version}")
        current = data.get("capture_path")
        if current == path:
            action = "unchanged"
        elif current:
            raise ValueError(f"{dataset_id}: the catalog row has a different capture path")
        elif write:
            data["capture_path"] = path
            register_dataset(data, store)
            saved = store.dataset_queries.load(dataset_id).to_dict()
            if saved.get("capture_path") != path:
                raise ValueError(f"{dataset_id}: the saved capture path differs")
            action = "added"
        else:
            action = "would_add"
        report.append(
            {
                "dataset_id": dataset_id,
                "survey_version": version,
                "points": len(path["coordinates"]),
                "action": action,
            }
        )
    return report


def main() -> None:
    """Run the backfill against the live catalog and print one JSON line per product."""

    parser = argparse.ArgumentParser()
    parser.add_argument("journal", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    journal = json.loads(args.journal.read_text(encoding="utf-8"))
    store = catalog_store_from_settings(store_kind="live", store_root="/nonexistent")
    rows = backfill(journal, store, write=args.write)
    for row in rows:
        print(json.dumps(row, sort_keys=True))
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["action"]] = counts.get(row["action"], 0) + 1
    print(json.dumps({"summary": counts, "products": len(rows), "write": args.write}))


if __name__ == "__main__":
    main()
