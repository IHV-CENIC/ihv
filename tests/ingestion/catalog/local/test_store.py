"""Tests for local map catalog persistence, STAC generation, and search."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.catalog.dataset_contracts import validate_dataset_record
from ingestion.workflows.pipeline import load_metadata, register_dataset, search_datasets
from ingestion.catalog.local.store import CatalogStore
from ingestion.contracts.validation import ValidationError


FIXTURES = Path("map/fixtures/datasets")


def test_register_dataset_writes_catalog_log_and_review_queue(tmp_path: Path) -> None:
    """Registering a review-needed fixture writes catalog, log, and review records."""

    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(
        load_metadata(FIXTURES / "needs_review_unknown_block.json"),
        store,
    )

    catalog_path = tmp_path / "catalog" / "datasets" / f"{record.dataset_id}.json"
    review_path = tmp_path / "review_queue" / f"{record.dataset_id}.json"

    assert catalog_path.exists()
    assert review_path.exists()
    assert (tmp_path / "logs" / "catalog_audit.jsonl").exists()
    assert (
        tmp_path / "catalog" / "history" / "dataset" / "drone-video-20260320-unknown.jsonl"
    ).exists()
    assert (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-drone-rgb-video"
        / f"{record.dataset_id}.json"
    ).exists()
    assert json.loads(review_path.read_text(encoding="utf-8"))["reasons"] == [
        "processing_state is needs_review",
        "missing block_id for spatial media",
        "missing bbox for spatial media",
        "review_notes present",
    ]
    assert "review_queued" in (tmp_path / "logs" / "ingestion_events.jsonl").read_text(
        encoding="utf-8"
    )
    audit_events = [
        json.loads(line)
        for line in (tmp_path / "logs" / "catalog_audit.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert audit_events[0]["action"] == "dataset_registered"
    assert audit_events[0]["previous_state"] is None
    assert audit_events[0]["record_type"] == "dataset"
    assert audit_events[0]["source"] == "local_catalog_store"


def test_register_dataset_writes_stac_collections_and_item(tmp_path: Path) -> None:
    """Registering a valid fixture creates local STAC collection and item JSON."""

    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(load_metadata(FIXTURES / "i360_h4_20260107.json"), store)

    collection_path = tmp_path / "catalog" / "stac" / "collections" / "ihv-i360-row-video.json"
    item_path = (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-i360-row-video"
        / "i360-20260107-h4-vid-022.json"
    )
    item = json.loads(item_path.read_text(encoding="utf-8"))

    assert collection_path.exists()
    assert record.data["stac_collection_id"] == "ihv-i360-row-video"
    assert record.data["stac_item_id"] == "i360-20260107-h4-vid-022"
    assert item["type"] == "Feature"
    assert item["collection"] == "ihv-i360-row-video"
    assert item["bbox"] == [-122.906, 38.45, -122.899, 38.456]
    assert item["geometry"]["type"] == "Polygon"
    assert item["properties"]["ihv:block_id"] == "H4"


def test_register_sensor_dataset_writes_stac_point_geometry(tmp_path: Path) -> None:
    """Sensor time-series references keep their point geometry in STAC."""

    store = CatalogStore.from_path(tmp_path)
    register_dataset(load_metadata(FIXTURES / "sensor_b_north_202604.json"), store)

    item_path = (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-sensor-timeseries"
        / "sensor-timeseries-b-north-202604.json"
    )
    item = json.loads(item_path.read_text(encoding="utf-8"))

    assert item["bbox"] == [
        -122.894511299,
        38.461896796,
        -122.894511299,
        38.461896796,
    ]
    assert item["geometry"] == {
        "type": "Point",
        "coordinates": [-122.894511299, 38.461896796],
    }


def test_rewriting_catalog_records_audits_the_replaced_state(tmp_path: Path) -> None:
    """Every local catalog owner records the payload its rewrite replaced."""

    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(load_metadata(FIXTURES / "drone_rgb_p_20260318.json"), store)
    dataset_id = record.dataset_id

    store.dataset_writes.update(
        validate_dataset_record({**record.to_dict(), "processing_state": "published"})
    )
    for role in ("raw", "derived"):
        store.related_record_writes.save(
            dataset_id,
            {"asset_id": "cog", "role": role},
            kind="asset",
        )
    for revision in (1, 2):
        store.stac.save_item(
            {
                "id": "rewritten-item",
                "collection": "ihv-drone-rgb-image",
                "properties": {"revision": revision},
            }
        )

    audit_rows = [
        json.loads(line)
        for line in (tmp_path / "logs" / "catalog_audit.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    replaced = {
        row["action"]: row["previous_state"]
        for row in audit_rows
        if row["previous_state"] is not None
    }

    assert replaced["dataset_updated"]["processing_state"] == record.processing_state
    assert replaced["asset_attached"]["role"] == "raw"
    assert replaced["stac_item_saved"]["properties"] == {"revision": 1}
    assert json.loads(
        (
            tmp_path
            / "catalog"
            / "stac"
            / "items"
            / "ihv-drone-rgb-image"
            / "rewritten-item.json"
        ).read_text(encoding="utf-8")
    )["properties"] == {"revision": 2}


def test_search_datasets_filters_by_space_time_and_modality(tmp_path: Path) -> None:
    """Local catalog search supports the same core filters planned for stac-fastapi."""

    store = CatalogStore.from_path(tmp_path)
    for fixture_name in (
        "i360_h4_20260107.json",
        "drone_rgb_p_20260318.json",
        "sensor_b_north_202604.json",
    ):
        register_dataset(load_metadata(FIXTURES / fixture_name), store)

    result = search_datasets(
        store,
        {
            "block_id": "P",
            "start_time": "2026-03-18T00:00:00Z",
            "end_time": "2026-03-18T23:59:59Z",
            "modality": "rgb",
            "processing_state": "registered",
        },
    )

    assert result["numberMatched"] == 1
    assert result["features"][0]["id"] == "drone-rgb-20260318-p"
    assert result["query"] == {
        "start_time": "2026-03-18T00:00:00Z",
        "end_time": "2026-03-18T23:59:59Z",
        "block_id": "P",
        "modality": "rgb",
        "processing_state": "registered",
    }


def test_search_datasets_filters_by_bbox(tmp_path: Path) -> None:
    """Bounding-box catalog searches only return records with intersecting extents."""

    store = CatalogStore.from_path(tmp_path)
    register_dataset(load_metadata(FIXTURES / "i360_h4_20260107.json"), store)
    register_dataset(load_metadata(FIXTURES / "drone_rgb_p_20260318.json"), store)

    result = search_datasets(store, {"bbox": [-122.912, 38.439, -122.908, 38.451]})

    assert result["numberMatched"] == 1
    assert result["features"][0]["id"] == "drone-rgb-20260318-p"


def test_search_datasets_rejects_inverted_bbox(tmp_path: Path) -> None:
    """Catalog search keeps rejecting invalid bbox bounds after helper consolidation."""

    store = CatalogStore.from_path(tmp_path)
    register_dataset(load_metadata(FIXTURES / "drone_rgb_p_20260318.json"), store)

    with pytest.raises(
        ValidationError,
        match="bbox min values must be less than or equal to max values",
    ):
        search_datasets(store, {"bbox": [-122.899, 38.456, -122.906, 38.45]})
