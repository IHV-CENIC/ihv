"""Protect verified product registration, spatial metadata, and accuracy evidence."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from ingestion.sorting.sorted_odm_planning import build_sorted_odm_pipeline_report
import ingestion.sorting.sorted_odm_publication as sorted_odm_publication
from ingestion.sorting.sorted_odm_registration import register_published_sorted_odm_products
from ingestion.catalog.stac_items import dataset_to_stac_item
from ingestion.catalog.store import CatalogStore

from tests.support.sorted_odm_pipeline_test_support import (
    _metadata_report,
)


def test_public_cog_spatial_metadata_serializes_geojson_ordered_bounds(
    monkeypatch: Any,
) -> None:
    """GDAL polygon vertices retain canonical bbox order after numeric normalization."""

    extent = {
        "type": "Polygon",
        "coordinates": [[[-122.5, 38.4], [-122.1, 38.2], [-122.3, 38.8]]],
    }
    monkeypatch.setattr(
        sorted_odm_publication.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(stdout=json.dumps({"wgs84Extent": extent})),
    )

    assert sorted_odm_publication.public_cog_spatial_metadata(
        "https://example.test/cog.tif"
    ) == {
        "bbox": [-122.5, 38.2, -122.1, 38.8],
        "footprint": extent,
    }


def test_catalog_registration_skips_missing_cog_then_registers_verified_product(
    tmp_path,
) -> None:
    """A source can register before the COG exists; the derived item waits for public proof."""

    report = build_sorted_odm_pipeline_report(
        _metadata_report(),
        selected_set_id="H4/2026-01-08/m3m/DJI_202601081557_002",
    )
    report["orthomosaic_products"][0]["processing_metadata"]["source_rtk_summary"] = {
        "solution_counts": {"fixed": 0, "float": 1, "unknown": 0},
        "correction_age_seconds": {"known_count": 1, "above_10_count": 1},
    }
    store = CatalogStore.from_path(tmp_path / "catalog")

    missing = register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: False,
    )
    registered = register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    assert missing["source_registration"]["registered_dataset_ids"] == [
        "drone-multispectral-20260108-h4-dji-202601081557-002"
    ]
    assert missing["summary"] == {
        "registered_orthomosaic_count": 0,
        "skipped_orthomosaic_count": 1,
        "by_skip_reason": {"published_cog_not_found": 1},
    }
    assert registered["registered_orthomosaic_dataset_ids"] == [
        "derived-odm-h4-202601081557-002"
    ]
    derived = store.dataset_queries.load("derived-odm-h4-202601081557-002")
    assert derived.processing_state == "published"
    assert derived.data["ihv_storage_prefix"] == (
        "IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/"
    )
    source = store.dataset_queries.load("drone-multispectral-20260108-h4-dji-202601081557-002")
    assert source.data["ihv_storage_prefix"] == (
        "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/"
    )
    assert derived.data["derived_from"] == [
        "drone-multispectral-20260108-h4-dji-202601081557-002"
    ]
    assert derived.data["source_set_id"] == (
        "drone-multispectral-20260108-h4-dji-202601081557-002"
    )
    assert derived.data["source_metadata"] == {
        "capture_date": "2026-01-08",
        "set_name": "DJI_202601081557_002",
        "source": "m3m",
        "source_inputs": [
            {
                "dataset_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
                "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
            }
        ],
    }
    assert (
        dataset_to_stac_item(derived)["properties"]["ihv:processing_metadata"][
            "absolute_accuracy_status"
        ]
        == "unverified"
    )
    assert dataset_to_stac_item(derived)["properties"]["ihv:processing_metadata"][
        "source_rtk_summary"
    ]["solution_counts"] == {"fixed": 0, "float": 1, "unknown": 0}


def test_rgb_product_marks_absolute_accuracy_unverified_in_stac(tmp_path) -> None:
    """RGB and multispectral products use the same public accuracy status."""

    metadata = _metadata_report()
    source = metadata["set_validation"]["sets"][0]
    source["asset_class"] = "drone_rgb_image"
    source["modality"] = "rgb"
    report = build_sorted_odm_pipeline_report(
        metadata,
        selected_set_id=source["relative_set_path"],
    )
    assert report["orthomosaic_products"][0]["modality"] == "rgb_orthomosaic"
    store = CatalogStore.from_path(tmp_path / "catalog")

    register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    derived = store.dataset_queries.load("derived-odm-h4-202601081557-002")
    assert (
        dataset_to_stac_item(derived)["properties"]["ihv:processing_metadata"][
            "absolute_accuracy_status"
        ]
        == "unverified"
    )


@pytest.mark.parametrize("accuracy_status", [None, "verified"])
def test_manual_odm_product_is_unverified(tmp_path, accuracy_status) -> None:
    """A manually authored product cannot omit or overstate public accuracy."""

    metadata = _metadata_report()
    source = metadata["set_validation"]["sets"][0]
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=source["relative_set_path"]
    )
    product = report["orthomosaic_products"][0]
    if accuracy_status is None:
        del product["processing_metadata"]["absolute_accuracy_status"]
    else:
        product["processing_metadata"]["absolute_accuracy_status"] = accuracy_status
    store = CatalogStore.from_path(tmp_path / "catalog")

    register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    derived = store.dataset_queries.load(product["dataset_id"])
    assert (
        dataset_to_stac_item(derived)["properties"]["ihv:processing_metadata"][
            "absolute_accuracy_status"
        ]
        == "unverified"
    )


def test_catalog_registration_uses_cog_location_without_declared_product_prefix(
    tmp_path,
) -> None:
    """A missing product prefix must not create a fictitious sorted dataset path."""

    report = build_sorted_odm_pipeline_report(
        _metadata_report(),
        selected_set_id="H4/2026-01-08/m3m/DJI_202601081557_002",
    )
    product = report["orthomosaic_products"][0]
    product.pop("ihv_storage_prefix")
    product["storage_uri"] = (
        "s3://ihv-cenic/IHV/PUBLISHED/COG/BLOCKS/H4/2026-01-08/m3m/"
        "DJI_202601081557_002/odm_orthophoto.cog.tif"
    )
    product["public_asset_uri"] = product["storage_uri"].replace(
        "s3://ihv-cenic/", "https://s3-west.nrp-nautilus.io/ihv-cenic/"
    )
    store = CatalogStore.from_path(tmp_path / "catalog")

    register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    derived = store.dataset_queries.load("derived-odm-h4-202601081557-002")
    assert derived.data["storage_uri"] == product["storage_uri"]
    assert derived.data["ihv_storage_prefix"] == (
        "IHV/PUBLISHED/COG/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/"
    )


def test_catalog_registration_accepts_source_destination_uri_without_prefix(tmp_path) -> None:
    """Accept an explicit source destination URI without a declared product prefix."""
    report = build_sorted_odm_pipeline_report(
        _metadata_report(),
        selected_set_id="H4/2026-01-08/m3m/DJI_202601081557_002",
    )
    report["sets"][0]["sorting_candidate"].pop("destination_prefix")
    store = CatalogStore.from_path(tmp_path / "catalog")

    result = register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )

    assert result["registered_orthomosaic_dataset_ids"] == ["derived-odm-h4-202601081557-002"]


@pytest.mark.parametrize("public_cog_available", [False, True])
def test_catalog_registration_rejects_a_false_declared_cog_prefix_before_source_write(
    tmp_path,
    public_cog_available: bool,
) -> None:
    """A plan must not persist a sorted alias for a COG stored elsewhere."""

    report = build_sorted_odm_pipeline_report(
        _metadata_report(),
        selected_set_id="H4/2026-01-08/m3m/DJI_202601081557_002",
    )
    product = report["orthomosaic_products"][0]
    product["ihv_storage_prefix"] = "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/"
    store = CatalogStore.from_path(tmp_path / "catalog")

    with pytest.raises(ValueError, match="outside ihv_storage_prefix"):
        register_published_sorted_odm_products(
            report,
            store,
            public_asset_probe=lambda _uri: public_cog_available,
            public_spatial_metadata_resolver=lambda _uri: None,
        )
    with pytest.raises(FileNotFoundError):
        store.dataset_queries.load("drone-multispectral-20260108-h4-dji-202601081557-002")


def test_catalog_registration_uses_verified_cog_footprint_when_source_gps_is_missing(
    tmp_path,
) -> None:
    """A published COG supplies pgSTAC-required geometry when extraction has no GPS points."""

    metadata_report = _metadata_report()
    metadata_report["set_validation"]["sets"][0]["extracted_metadata"].pop("capture_geometry")
    report = build_sorted_odm_pipeline_report(
        metadata_report,
        selected_set_id="H4/2026-01-08/m3m/DJI_202601081557_002",
    )
    store = CatalogStore.from_path(tmp_path / "catalog")
    footprint = {
        "type": "Polygon",
        "coordinates": [
            [
                [-122.899, 38.454],
                [-122.897, 38.454],
                [-122.897, 38.456],
                [-122.899, 38.456],
                [-122.899, 38.454],
            ]
        ],
    }

    register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: {
            "bbox": [-122.899, 38.454, -122.897, 38.456],
            "footprint": footprint,
        },
    )

    source = store.dataset_queries.load("drone-multispectral-20260108-h4-dji-202601081557-002")
    derived = store.dataset_queries.load("derived-odm-h4-202601081557-002")
    assert source.data["geometry"] == footprint
    assert source.data["bbox"] == [-122.899, 38.454, -122.897, 38.456]
    assert derived.data["geometry"] == footprint
    assert derived.data["bbox"] == [-122.899, 38.454, -122.897, 38.456]
