"""Tests for direct STAC collection and browser-loadable item owners."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.catalog.stac import collection_definitions as stac_collections
from ingestion.catalog.stac import items as stac_items
from ingestion.catalog.dataset_contracts import DatasetRecord, validate_dataset_record
from ingestion.workflows.pipeline import load_metadata
from ingestion.catalog.stac.items import dataset_to_stac_item


FIXTURES = Path("map/fixtures/datasets")
CAPTURE_PATH = {"type": "LineString", "coordinates": [[-122.899, 38.454], [-122.897, 38.456]]}


def test_stac_collections_and_items_have_direct_owners() -> None:
    """Keep collection definitions separate from item and asset rendering."""

    assert stac_collections.__all__ == [
        "STAC_VERSION",
        "initial_stac_collections",
        "stac_collection_id",
    ]
    assert stac_items.__all__ == ["dataset_to_stac_item", "infer_scale"]
    for name in ("dataset_to_stac_item", "infer_scale"):
        assert name not in stac_collections.__dict__
    for name in ("initial_stac_collections", "stac_collection_id"):
        assert name not in stac_items.__dict__
    for name in ("Any", "DatasetRecord", "Iterable", "Mapping", "normalize_bbox"):
        assert name not in stac_collections.__dict__
        assert name not in stac_items.__dict__
    assert "ASSET_CLASS_COLLECTIONS" not in stac_collections.__dict__
    assert "COLLECTION_TITLES" not in stac_collections.__dict__
    assert not Path("ingestion/stac_serialization.py").exists()

    pipeline_source = Path("ingestion/workflows/pipeline.py").read_text(encoding="utf-8")
    search_source = Path("ingestion/catalog/stac/search.py").read_text(encoding="utf-8")
    assert "from ingestion.catalog.stac.collection_definitions import" in pipeline_source
    assert "from ingestion.catalog.stac.items import" in pipeline_source
    assert "from ingestion.catalog.stac.collection_definitions import" in search_source
    assert "from ingestion.catalog.stac.items import" in search_source
    assert "stac_serialization" not in pipeline_source
    assert "stac_serialization" not in search_source


def test_stac_item_prefers_explicit_published_http_asset_urls() -> None:
    """Published HTTP(S) links replace internal storage URIs in STAC assets."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["public_asset_uri"] = "https://assets.example.test/i360.cog.tif"
    payload["media_type"] = "image/tiff; application=geotiff; profile=cloud-optimized"
    record = validate_dataset_record(payload)
    item = dataset_to_stac_item(
        record,
        attached_assets=[
            {
                "asset_id": "thumbnail",
                "asset_uri": "s3://ihv-cenic/thumb.jpg",
                "public_asset_uri": "https://assets.example.test/thumb.jpg",
                "role": "thumbnail",
            }
        ],
        products=[
            {
                "product_name": "cog",
                "asset_uri": "s3://ihv-cenic/cog.tif",
                "public_asset_uri": "http://assets.example.test/cog.tif",
            }
        ],
    )

    assert item["assets"]["data"]["href"] == "https://assets.example.test/i360.cog.tif"
    assert item["assets"]["data"]["title"] == "Published HTTP asset"
    assert item["assets"]["data"]["type"] == payload["media_type"]
    assert item["assets"]["thumbnail"]["href"] == "https://assets.example.test/thumb.jpg"
    assert item["assets"]["cog"]["href"] == "http://assets.example.test/cog.tif"


def test_stac_item_keeps_boundary_clips_inside_one_product() -> None:
    """Expose typed clip assets without creating another catalog item."""

    payload = load_metadata(FIXTURES / "derived_rgb_20260601_orthomosaic.json")
    record = validate_dataset_record(payload)
    item = dataset_to_stac_item(
        record,
        attached_assets=[
            {
                "asset_id": "clip-big-1",
                "asset_uri": "s3://ihv-cenic/clip-big-1.cog.tif",
                "public_asset_uri": "https://assets.example.test/clip-big-1.cog.tif",
                "media_type": "image/tiff; application=geotiff; profile=cloud-optimized",
                "role": "boundary-clip",
                "boundary_id": "big-1-id",
                "boundary_name": "Big 1/Still boundary",
                "boundary_type": "ugcs_route_boundary",
            }
        ],
    )

    assert item["id"] == record.dataset_id
    assert item["assets"]["data"]["href"] == payload["public_asset_uri"]
    assert item["assets"]["clip-big-1"] == {
        "href": "https://assets.example.test/clip-big-1.cog.tif",
        "roles": ["boundary-clip"],
        "title": "clip-big-1",
        "type": "image/tiff; application=geotiff; profile=cloud-optimized",
        "ihv:boundary_id": "big-1-id",
        "ihv:boundary_name": "Big 1/Still boundary",
        "ihv:boundary_type": "ugcs_route_boundary",
    }


def test_stac_item_rejects_untyped_boundary_clip() -> None:
    """A clip must name one typed boundary before it becomes public."""

    record = validate_dataset_record(
        load_metadata(FIXTURES / "derived_rgb_20260601_orthomosaic.json")
    )
    with pytest.raises(ValueError, match="boundary-clip asset requires"):
        dataset_to_stac_item(
            record,
            attached_assets=[
                {
                    "asset_id": "clip-unknown",
                    "asset_uri": "s3://ihv-cenic/clip.cog.tif",
                    "role": "boundary-clip",
                }
            ],
        )


def test_published_rgb_cog_fixture_exposes_a_map_loadable_asset() -> None:
    """The published Pix4D orthomosaic is discoverable as an HTTPS COG asset."""

    record = validate_dataset_record(
        load_metadata(FIXTURES / "derived_rgb_20260601_orthomosaic.json")
    )
    item = dataset_to_stac_item(record)

    assert item["collection"] == "ihv-derived-rasters"
    assert item["properties"]["ihv:processing_state"] == "published"
    assert item["assets"]["data"] == {
        "href": (
            "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/COG/GIS/"
            "IHV-2026-06-01/Orthomosaic.rgb.cog.tif"
        ),
        "roles": ["data"],
        "title": "Published HTTP asset",
        "type": "image/tiff; application=geotiff; profile=cloud-optimized",
    }


def test_stac_item_preserves_derived_from_source_dataset_ids() -> None:
    """Derived raster items expose their source dataset linkage in STAC properties."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["asset_class"] = "derived_raster"
    payload["derived_from"] = ["drone-multispectral-20260108-h4"]
    record = validate_dataset_record(payload)

    item = dataset_to_stac_item(record)

    assert item["properties"]["ihv:derived_from"] == ["drone-multispectral-20260108-h4"]


def test_stac_item_shows_the_stored_capture_path() -> None:
    """A product with a flight path shows it beside its raster outline."""

    payload = load_metadata(FIXTURES / "derived_rgb_20260601_orthomosaic.json")
    outline_only = dataset_to_stac_item(validate_dataset_record(payload))
    assert "ihv:capture_path" not in outline_only["properties"]
    payload["capture_path"] = CAPTURE_PATH

    item = dataset_to_stac_item(validate_dataset_record(payload))

    assert item["properties"]["ihv:capture_path"] == CAPTURE_PATH
    assert item["geometry"] == outline_only["geometry"]
    assert item["geometry"]["type"] == "Polygon"


def test_stac_item_shows_the_measured_boundary_coverage() -> None:
    """A raster that covers part of its block shows the measured share of each boundary."""

    payload = load_metadata(FIXTURES / "derived_rgb_20260601_orthomosaic.json")
    unmeasured = dataset_to_stac_item(validate_dataset_record(payload))
    assert "ihv:boundary_coverage" not in unmeasured["properties"]
    coverage = {
        "measured_at": "2026-12-05T23:56:00Z",
        "method": "cog_boundary_coverage",
        "boundaries": [
            {"boundary_id": "vineyard_block:cd", "boundary_name": "Cd", "valid_percent": 24.2}
        ],
    }
    payload["boundary_coverage"] = coverage

    item = dataset_to_stac_item(validate_dataset_record(payload))

    assert item["properties"]["ihv:boundary_coverage"] == coverage


def test_stac_item_keeps_a_source_set_capture_path_out_of_its_properties() -> None:
    """Only a derived raster shows a flight path as a property."""

    payload = load_metadata(FIXTURES / "drone_multispectral_p_20260318.json")
    payload["capture_path"] = CAPTURE_PATH

    item = dataset_to_stac_item(validate_dataset_record(payload))

    assert "ihv:capture_path" not in item["properties"]


def test_stac_item_rejects_non_http_published_asset_urls() -> None:
    """The publication field cannot silently reintroduce unsupported URI schemes."""

    payload = load_metadata(FIXTURES / "i360_h4_20260107.json")
    payload["public_asset_uri"] = "s3://ihv-cenic/not-published.tif"
    record = validate_dataset_record(payload)

    with pytest.raises(ValueError, match="public_asset_uri"):
        dataset_to_stac_item(record)


def test_stac_keeps_a_route_group_product_without_one_route_alias() -> None:
    """A route-group product keeps its group in the survey record and has no route alias."""

    survey = {
        "route_boundary_id": "Big 3/Still boundary+Big 4/Still boundary",
        "processing_revision": "v1",
        "version": "a" * 64,
    }
    folder = "IHV/PUBLISHED/UGCS/Big-3+Big-4/2026-03-26/m3m/mission-big-3-big-4-20260326-v1"
    record = DatasetRecord(
        {
            "dataset_id": "derived-group",
            "route_boundary_id": None,
            "block_id": None,
            "source": "m3m",
            "capture_start": "2026-03-26T19:41:00Z",
            "capture_end": "2026-03-26T19:56:00Z",
            "asset_class": "derived_raster",
            "modality": "multispectral_image",
            "processing_state": "processed",
            "processing_metadata": {"survey_area": survey},
            "storage_uri": f"s3://ihv-cenic/{folder}/odm_orthophoto.cog.tif",
        }
    )
    item = dataset_to_stac_item(record)
    assert "ihv:route_alias" not in item["properties"]
    assert "ihv:route_boundary_id" not in item["properties"]
    assert item["properties"]["ihv:processing_metadata"] == {"survey_area": survey}
