"""Boundary clip attachment keeps one full mosaic catalog product."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.workflows.pipeline import attach_boundary_clip, load_metadata, register_dataset
from ingestion.catalog.local.store import CatalogStore


_FIXTURE = Path("map/fixtures/datasets/derived_rgb_20260601_orthomosaic.json")
_REVISION = "a" * 64


def _coverage(source_uri: str) -> dict[str, object]:
    """Return one pinned native-pixel clip report."""

    return {
        "source_uri": source_uri,
        "source_identity": {
            "etag": '"source-etag"',
            "content_length": "1024",
            "last_modified": "Wed, 23 Sep 2026 15:10:57 GMT",
        },
        "boundary_id": "ugcs_route_boundary:big-1-still-boundary",
        "boundary_name": "Big 1/Still boundary",
        "boundary_type": "ugcs_route_boundary",
        "boundary_snapshot_sha256": _REVISION,
        "inside_pixels": 16,
        "valid_pixels": 8,
        "valid_fraction": 0.5,
        "fraction_method": "native_valid_alpha_pixels_over_boundary_center_pixels",
    }


def _clip_uris(metadata: dict[str, object], name: str) -> tuple[str, str]:
    """Place one immutable clip beneath the full raster's folder."""

    return (
        str(metadata["storage_uri"]).rsplit("/", maxsplit=1)[0] + f"/clips/{name}.cog.tif",
        str(metadata["public_asset_uri"]).rsplit("/", maxsplit=1)[0]
        + f"/clips/{name}.cog.tif",
    )


def test_clip_attaches_to_existing_stac_item_and_retries_idempotently(tmp_path: Path) -> None:
    """The full mosaic stays at data and a clip adds no second item."""

    metadata = load_metadata(_FIXTURE)
    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(metadata, store)
    asset_uri, public_uri = _clip_uris(metadata, "big-1-a1")
    options = {
        "asset_id": "clip-big-1-a1",
        "asset_uri": asset_uri,
        "public_asset_uri": public_uri,
        "coverage": _coverage(str(metadata["public_asset_uri"])),
    }

    first = attach_boundary_clip(store, record.dataset_id, **options)
    second = attach_boundary_clip(store, record.dataset_id, **options)

    assert first == second
    assert len(store.related_record_queries.load(record.dataset_id, kind="asset")) == 1
    item_paths = list(store.layout.stac_items_dir.rglob("*.json"))
    assert len(item_paths) == 1
    item = json.loads(item_paths[0].read_text())
    assert item["id"] == record.dataset_id
    assert item["assets"]["data"]["href"] == metadata["public_asset_uri"]
    clip = item["assets"]["clip-big-1-a1"]
    assert clip["href"] == public_uri
    assert clip["roles"] == ["boundary-clip"]
    assert clip["ihv:boundary_id"] == _coverage("")["boundary_id"]
    assert first["valid_pixels"] == 8


def test_clip_rejects_wrong_source_and_asset_repointing(tmp_path: Path) -> None:
    """Reject false source identity before writes and preserve an existing clip key."""

    metadata = load_metadata(_FIXTURE)
    store = CatalogStore.from_path(tmp_path)
    record = register_dataset(metadata, store)
    asset_uri, public_uri = _clip_uris(metadata, "big-1-a1")
    wrong = _coverage("https://assets.example.test/other.cog.tif")
    with pytest.raises(ValueError, match="source does not match"):
        attach_boundary_clip(
            store,
            record.dataset_id,
            asset_id="clip-big-1-a1",
            asset_uri=asset_uri,
            public_asset_uri=public_uri,
            coverage=wrong,
        )
    inconsistent = _coverage(str(metadata["public_asset_uri"]))
    inconsistent["valid_pixels"] = 9
    with pytest.raises(ValueError, match="valid native-pixel coverage"):
        attach_boundary_clip(
            store,
            record.dataset_id,
            asset_id="clip-big-1-a1",
            asset_uri=asset_uri,
            public_asset_uri=public_uri,
            coverage=inconsistent,
        )
    assert store.related_record_queries.load(record.dataset_id, kind="asset") == []

    coverage = _coverage(str(metadata["public_asset_uri"]))
    attach_boundary_clip(
        store,
        record.dataset_id,
        asset_id="clip-big-1-a1",
        asset_uri=asset_uri,
        public_asset_uri=public_uri,
        coverage=coverage,
    )
    other_uri, other_public = _clip_uris(metadata, "big-1-a2")
    with pytest.raises(ValueError, match="already names a different object"):
        attach_boundary_clip(
            store,
            record.dataset_id,
            asset_id="clip-big-1-a1",
            asset_uri=other_uri,
            public_asset_uri=other_public,
            coverage=coverage,
        )
    assert (
        store.related_record_queries.load(record.dataset_id, kind="asset")[0]["asset_uri"]
        == asset_uri
    )
    with pytest.raises(ValueError, match="different clip already represents"):
        attach_boundary_clip(
            store,
            record.dataset_id,
            asset_id="clip-big-1-a2",
            asset_uri=other_uri,
            public_asset_uri=other_public,
            coverage=coverage,
        )
