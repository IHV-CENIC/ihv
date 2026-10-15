"""Tests for direct sorted M3M ODM planning and registration owners."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import ingestion.sorted_odm_planning as sorted_odm_planning
import ingestion.sorted_odm_contracts as sorted_odm_contracts
import ingestion.sorted_odm_publication as sorted_odm_publication
import ingestion.sorted_odm_registration as sorted_odm_registration
from ingestion.sorted_odm_planning import build_sorted_odm_pipeline_report
from ingestion.sorted_odm_registration import (
    register_published_sorted_odm_products,
)
from ingestion.dagster.dagster_sorted_odm_run_config import (
    map_sorted_odm_pipeline_run_config,
)
from ingestion.store import CatalogStore
from ingestion.pipeline import register_dataset
from ingestion.stac_items import dataset_to_stac_item


def test_sorted_odm_owners_keep_contracts_planning_and_publication_separate() -> None:
    """Keep COG contracts, planning, registration, and network helpers separate."""

    for owner in (sorted_odm_planning, sorted_odm_registration):
        assert "public_asset_is_available" not in owner.__dict__
        assert "public_cog_spatial_metadata" not in owner.__dict__
    assert sorted_odm_contracts.__all__ == [
        "COG_MEDIA_TYPE",
        "PUBLIC_S3_BASE_URL",
        "SOURCE_PROVENANCE_FIELDS",
        "SUPPORTED_ASSET_CLASSES",
        "build_orthomosaic_product",
        "prepare_sorted_odm_set",
        "source_dataset_id",
    ]
    assert sorted_odm_planning.__all__ == [
        "build_sorted_odm_pipeline_report",
        "build_sorted_odm_pipeline_report_from_path",
    ]
    for name in sorted_odm_contracts.__all__:
        assert name not in sorted_odm_planning.__dict__
    assert sorted_odm_registration.__all__ == [
        "register_published_sorted_odm_products",
        "register_published_sorted_odm_products_from_path",
    ]
    assert sorted_odm_publication.__all__ == [
        "PublicAssetProbe",
        "PublicSpatialMetadataResolver",
        "hydrate_missing_spatial_metadata",
        "public_asset_is_available",
        "public_cog_spatial_metadata",
        "verify_public_cog",
    ]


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


def test_selected_ready_m3m_set_plans_odm_and_published_cog_contract() -> None:
    """One selected multispectral set becomes an auditable ODM/COG plan."""

    report = build_sorted_odm_pipeline_report(
        _metadata_report(),
        selected_set_id="drone-multispectral-20260108-h4-dji-202601081557-002",
    )

    assert report["sets"][0]["set_id"] == (
        "drone-multispectral-20260108-h4-dji-202601081557-002"
    )
    odm_job = next(job for job in report["derivative_jobs"] if job["product_name"] == "odm")
    assert odm_job["source_uri"] == (
        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/"
    )
    assert odm_job["destination_uri"].endswith("/derivatives/odm/")
    assert report["summary"]["sorted_odm_pipeline"] == {
        "eligible_set_count": 1,
        "expected_cog_count": 1,
        "planned_odm_job_count": 1,
        "selected_set_count": 1,
        "skipped_set_count": 0,
    }
    assert report["orthomosaic_products"] == [
        {
            "asset_class": "derived_raster",
            "bbox": [-122.899, 38.454, -122.897, 38.456],
            "block_id": "H4",
            "capture_end": "2026-01-08T15:59:39Z",
            "capture_start": "2026-01-08T15:54:12Z",
            "dataset_id": "derived-odm-h4-202601081557-002",
            "ihv_storage_prefix": (
                "IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/"
            ),
            "derived_from": ["drone-multispectral-20260108-h4-dji-202601081557-002"],
            "media_type": "image/tiff; application=geotiff; profile=cloud-optimized",
            "modality": "multispectral_orthomosaic",
            "odm_orthophoto_uri": (
                "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/"
                "DJI_202601081557_002/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
            ),
            "processing_state": "published",
            "processing_metadata": {
                "absolute_accuracy_status": "unverified",
                "source_orthophoto_uri": (
                    "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/"
                    "DJI_202601081557_002/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
                ),
                "tool": "opendronemap",
            },
            "public_asset_uri": (
                "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/"
                "2026-01-08/m3m/DJI_202601081557_002/odm_orthophoto.cog.tif"
            ),
            "source": "derived",
            "source_asset_class": "drone_multispectral",
            "source_metadata": {
                "capture_date": "2026-01-08",
                "set_name": "DJI_202601081557_002",
                "source": "m3m",
            },
            "source_set_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
            "storage_uri": (
                "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-01-08/m3m/"
                "DJI_202601081557_002/odm_orthophoto.cog.tif"
            ),
        }
    ]


def test_sorted_odm_pipeline_rejects_non_m3m_or_unready_selection() -> None:
    """The selected-source gate prevents unrelated or review-needed sets from submitting."""

    report = build_sorted_odm_pipeline_report(
        _metadata_report(),
        selected_set_id="H4/2026-01-09/i360/clip-001",
    )

    assert report["derivative_jobs"] == []
    assert report["orthomosaic_products"] == []
    assert report["summary"]["sorted_odm_pipeline"]["reason"] == "selected_set_not_odm_imagery"


def test_sorted_odm_public_cog_uri_escapes_block_path_characters() -> None:
    """Public COG probes must remain valid for real block names containing spaces."""

    metadata_report = _metadata_report()
    source = metadata_report["set_validation"]["sets"][0]
    source["path_metadata"]["block_id"] = "B North"
    source["relative_set_path"] = "B North/2026-01-08/m3m/DJI_202601081557_002"
    source["set_prefix"] = "IHV/SORTED/BLOCKS/B North/2026-01-08/m3m/DJI_202601081557_002"

    report = build_sorted_odm_pipeline_report(
        metadata_report,
        selected_set_id="B North/2026-01-08/m3m/DJI_202601081557_002",
    )

    product = report["orthomosaic_products"][0]
    assert product["public_asset_uri"] == (
        "https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/B-North/"
        "2026-01-08/m3m/DJI_202601081557_002/odm_orthophoto.cog.tif"
    )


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

    register_published_sorted_odm_products(report, store, public_asset_probe=lambda _uri: True)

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

    register_published_sorted_odm_products(report, store, public_asset_probe=lambda _uri: True)

    derived = store.dataset_queries.load(product["dataset_id"])
    assert (
        dataset_to_stac_item(derived)["properties"]["ihv:processing_metadata"][
            "absolute_accuracy_status"
        ]
        == "unverified"
    )


def _grouped_registration_report() -> dict[str, Any]:
    metadata = _metadata_report()
    source = metadata["set_validation"]["sets"][0]
    source["set_prefix"] = "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/group-001"
    source["source_inputs"] = [
        {
            "dataset_id": "old-source-one",
            "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
            "source": "DJI_202601081557_002",
        },
        {
            "dataset_id": "old-source-two",
            "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081620_003",
            "source": "DJI_202601081620_003",
        },
    ]
    return build_sorted_odm_pipeline_report(
        metadata, selected_set_id=source["relative_set_path"]
    )


def _register_physical_test_source(
    store: CatalogStore, dataset_id: str, set_prefix: str
) -> None:
    register_dataset(
        {
            "dataset_id": dataset_id,
            "asset_class": "drone_multispectral",
            "modality": "multispectral",
            "source": "m3m",
            "capture_start": "2026-01-08T00:00:00Z",
            "capture_end": "2026-01-08T23:59:59Z",
            "processing_state": "registered",
            "bbox": [-122.899, 38.454, -122.897, 38.456],
            "geometry": {"type": "Point", "coordinates": [-122.898, 38.455]},
            "storage_uri": f"s3://ihv-cenic/{set_prefix}/",
        },
        store,
    )


def test_group_registration_requires_physical_sources_without_creating_group_alias(
    tmp_path,
) -> None:
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    group_id = report["sets"][0]["set_id"]

    with pytest.raises(ValueError, match="source prefix has 0 catalog records"):
        register_published_sorted_odm_products(
            report, store, public_asset_probe=lambda _uri: True
        )

    assert store.dataset_queries.list() == []
    assert group_id not in [row.dataset_id for row in store.dataset_queries.list()]


def test_group_registration_reuses_exact_physical_sources_and_corrects_alias_ids(
    tmp_path,
) -> None:
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    inputs = report["orthomosaic_products"][0]["source_metadata"]["source_inputs"]
    _register_physical_test_source(store, "canonical-one", inputs[0]["set_prefix"])
    _register_physical_test_source(store, "canonical-two", inputs[1]["set_prefix"])

    result = register_published_sorted_odm_products(
        report, store, public_asset_probe=lambda _uri: True
    )

    assert result["source_registration"]["registered_dataset_ids"] == []
    assert result["source_registration"]["skipped_sets"][0]["reason"] == "virtual_group_source"
    assert result["registered_orthomosaic_dataset_ids"] == [
        report["orthomosaic_products"][0]["dataset_id"]
    ]
    derived = store.dataset_queries.load(result["registered_orthomosaic_dataset_ids"][0])
    assert derived.data["derived_from"] == ["canonical-one", "canonical-two"]
    assert [row["dataset_id"] for row in derived.data["source_metadata"]["source_inputs"]] == [
        "canonical-one",
        "canonical-two",
    ]
    assert report["sets"][0]["set_id"] not in [
        row.dataset_id for row in store.dataset_queries.list()
    ]


def test_group_registration_rejects_duplicate_records_at_one_physical_prefix(
    tmp_path,
) -> None:
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    inputs = report["orthomosaic_products"][0]["source_metadata"]["source_inputs"]
    _register_physical_test_source(store, "canonical-one", inputs[0]["set_prefix"])
    _register_physical_test_source(store, "duplicate-one", inputs[0]["set_prefix"])
    _register_physical_test_source(store, "canonical-two", inputs[1]["set_prefix"])

    with pytest.raises(ValueError, match="source prefix has 2 catalog records"):
        register_published_sorted_odm_products(
            report, store, public_asset_probe=lambda _uri: True
        )

    assert report["sets"][0]["set_id"] not in [
        row.dataset_id for row in store.dataset_queries.list()
    ]


def test_group_registration_rejects_repeated_physical_input(tmp_path) -> None:
    report = _grouped_registration_report()
    store = CatalogStore.from_path(tmp_path / "catalog")
    inputs = report["orthomosaic_products"][0]["source_metadata"]["source_inputs"]
    inputs[1]["set_prefix"] = inputs[0]["set_prefix"]
    _register_physical_test_source(store, "canonical-one", inputs[0]["set_prefix"])

    with pytest.raises(ValueError, match="lineage repeats a physical source"):
        register_published_sorted_odm_products(
            report, store, public_asset_probe=lambda _uri: True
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

    register_published_sorted_odm_products(report, store, public_asset_probe=lambda _uri: True)

    derived = store.dataset_queries.load("derived-odm-h4-202601081557-002")
    assert derived.data["storage_uri"] == product["storage_uri"]
    assert derived.data["ihv_storage_prefix"] == (
        "IHV/PUBLISHED/COG/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002/"
    )


def test_catalog_registration_accepts_source_destination_uri_without_prefix(tmp_path) -> None:
    report = build_sorted_odm_pipeline_report(
        _metadata_report(),
        selected_set_id="H4/2026-01-08/m3m/DJI_202601081557_002",
    )
    report["sets"][0]["sorting_candidate"].pop("destination_prefix")
    store = CatalogStore.from_path(tmp_path / "catalog")

    result = register_published_sorted_odm_products(
        report, store, public_asset_probe=lambda _uri: True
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
            report, store, public_asset_probe=lambda _uri: public_cog_available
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


def test_sorted_odm_dagster_config_uses_the_direct_two_stage_graph() -> None:
    """Planning feeds verified registration without a retired submission handoff."""

    config = map_sorted_odm_pipeline_run_config()
    plan = config["ops"]["map_sorted_odm_01_plan"]["config"]
    registration = config["ops"]["map_sorted_odm_02_stac_registration"]["config"]

    assert plan["selected_set_id"] == ""
    assert registration["position_review_path"] == ""
    assert set(config["ops"]) == {
        "map_sorted_odm_01_plan",
        "map_sorted_odm_02_stac_registration",
    }
    assert not Path("ingestion/scaleodm_client.py").exists()
    assert not Path("ingestion/scaleodm_submission.py").exists()


def _metadata_report() -> dict[str, object]:
    """Build one sorted metadata report with the validated sets ODM planning reads."""

    return {
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV/SORTED/BLOCKS",
            "uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/",
        },
        "set_validation": {
            "sets": [
                {
                    "asset_class": "drone_multispectral",
                    "classification_confidence": "high",
                    "extracted_metadata": {
                        "capture_end": "2026-01-08T15:59:39Z",
                        "capture_start": "2026-01-08T15:54:12Z",
                        "capture_geometry": {
                            "bbox": [-122.899, 38.454, -122.897, 38.456],
                        },
                    },
                    "file_count": 1330,
                    "modality": "multispectral",
                    "path_metadata": {
                        "block_id": "H4",
                        "capture_date": "2026-01-08",
                        "set_name": "DJI_202601081557_002",
                        "source": "m3m",
                    },
                    "relative_set_path": "H4/2026-01-08/m3m/DJI_202601081557_002",
                    "set_prefix": ("IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002"),
                    "status": "ready",
                    "total_size": 1_000,
                },
                {
                    "asset_class": "i360_row_video",
                    "modality": "i360",
                    "path_metadata": {
                        "block_id": "H4",
                        "capture_date": "2026-01-09",
                        "set_name": "clip-001",
                        "source": "i360",
                    },
                    "relative_set_path": "H4/2026-01-09/i360/clip-001",
                    "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-09/i360/clip-001",
                    "status": "ready",
                },
            ]
        },
    }


def test_ugcs_group_preserves_inputs_coverage_and_public_namespace() -> None:
    """Group products retain both source identities and the canonical UgCS path."""
    report = _metadata_report()
    source = report["set_validation"]["sets"][0]
    source["set_prefix"] = "IHV/SORTED/UGCS/Big-2/2026-01-08/m3m/group-001"
    source["source_inputs"] = [
        {"dataset_id": "source-one", "set_prefix": "first", "capture_date": "2026-01-08"},
        {"dataset_id": "source-two", "set_prefix": "second", "capture_date": "2026-01-08"},
    ]
    source["extracted_metadata"]["coverage_evidence"] = {"ratio": 0.95, "estimated": True}
    plan = build_sorted_odm_pipeline_report(
        report, selected_set_id=source["relative_set_path"]
    )
    product = plan["orthomosaic_products"][0]
    assert (
        product["storage_uri"]
        == "s3://ihv-cenic/IHV/PUBLISHED/UGCS/Big-2/2026-01-08/m3m/group-001/odm_orthophoto.cog.tif"
    )
    assert product["derived_from"] == ["source-one", "source-two"]
    assert product["source_metadata"]["source_inputs"] == source["source_inputs"]
    assert product["source_metadata"]["coverage_evidence"]["ratio"] == 0.95


def test_single_source_plan_rejects_another_captures_coverage() -> None:
    """Do not publish an individual coverage estimate for a different input."""

    report = _metadata_report()
    source = report["set_validation"]["sets"][0]
    source["source_inputs"] = [{"source": "DJI_202606261337_008", "dataset_id": "source-008"}]
    source["extracted_metadata"]["coverage_evidence"] = {
        "source": "M3M/DJI_202606261144_004",
        "ratio": 0.5294429901721973,
    }
    result = build_sorted_odm_pipeline_report(
        report, selected_set_id=source["relative_set_path"]
    )
    assert result["orthomosaic_products"] == []
    assert result["summary"]["sorted_odm_pipeline"]["skipped_set_count"] == 1
    assert result["skipped_sets"][0]["reason"] == "selected_set_coverage_source_mismatch"

    source["extracted_metadata"]["coverage_evidence"]["source"] = "M3M/DJI_202606261337_008"
    accepted = build_sorted_odm_pipeline_report(
        report, selected_set_id=source["relative_set_path"]
    )
    assert (
        accepted["orthomosaic_products"][0]["source_metadata"]["coverage_evidence"]
        == (source["extracted_metadata"]["coverage_evidence"])
    )


def test_sorted_route_association_survives_source_and_product_planning(tmp_path) -> None:
    """Approved route provenance supplies display identity without changing dataset IDs."""
    record = _metadata_report()["set_validation"]["sets"][0]
    record["path_metadata"]["block_id"] = ""
    record["extracted_metadata"]["coverage_evidence"] = {
        "associations": [
            {
                "boundary_id": "C High PG boundary",
                "boundary_type": "ugcs_route_boundary",
                "association_status": "approved",
            },
            {
                "boundary_id": "Big 1/Still boundary",
                "boundary_type": "ugcs_route_boundary",
                "association_status": "proposed",
            },
        ]
    }
    source_id = sorted_odm_contracts.source_dataset_id(record)
    prepared, reason = sorted_odm_contracts.prepare_sorted_odm_set(record, bucket="ihv-cenic")
    assert not reason
    assert prepared is not None
    assert prepared["dataset_id"] == source_id
    assert prepared["sorting_candidate"]["route_boundary_id"] == "C High PG boundary"
    product = sorted_odm_contracts.build_orthomosaic_product(
        prepared, bucket="ihv-cenic", public_s3_base_url="https://example.test"
    )
    assert product["route_boundary_id"] == "C High PG boundary"
    assert product["block_id"] is None
    metadata = _metadata_report()
    metadata["set_validation"]["sets"] = [record]
    report = build_sorted_odm_pipeline_report(metadata, selected_set_id=source_id)
    store = CatalogStore.from_path(tmp_path / "route-catalog")
    register_published_sorted_odm_products(report, store, public_asset_probe=lambda _uri: True)
    assert (
        store.dataset_queries.load(source_id).data["route_boundary_id"] == "C High PG boundary"
    )
    assert (
        store.dataset_queries.load(product["dataset_id"]).data["route_boundary_id"]
        == "C High PG boundary"
    )
    record["extracted_metadata"]["coverage_evidence"]["associations"][1][
        "association_status"
    ] = "approved"
    multi, _ = sorted_odm_contracts.prepare_sorted_odm_set(record, bucket="ihv-cenic")
    assert multi is not None
    assert not multi["sorting_candidate"].get("route_boundary_id")


@pytest.mark.parametrize(
    "asset_class,modality",
    [("drone_multispectral", "multispectral"), ("drone_rgb_image", "rgb")],
)
@pytest.mark.parametrize("same_id", [False, True])
@pytest.mark.parametrize("public", [False, True])
def test_cached_physical_source_reuses_catalog_without_rewriting_annotations(
    tmp_path, asset_class, modality, same_id, public
) -> None:
    """Cached routing identities preserve the canonical source and its related records."""

    metadata = _metadata_report()
    row = metadata["set_validation"]["sets"][0]
    row.update(asset_class=asset_class, modality=modality)
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=row["relative_set_path"]
    )
    frozen_report = copy.deepcopy(report)
    logical_id = report["sets"][0]["set_id"]
    canonical_id = logical_id if same_id else "canonical-retained-source"
    store = CatalogStore.from_path(tmp_path / "catalog")
    source = register_dataset(
        {
            "dataset_id": canonical_id,
            "asset_class": asset_class,
            "modality": modality,
            "source": "m3m",
            "capture_start": "2026-01-08T00:00:00Z",
            "capture_end": "2026-01-08T23:59:59Z",
            "processing_state": "registered",
            "storage_uri": "s3://ihv-cenic/" + row["set_prefix"].rstrip("/") + "/",
            "bbox": [-122.899, 38.454, -122.897, 38.456],
            "geometry": {"type": "Point", "coordinates": [-122.898, 38.455]},
            "source_metadata": {
                "owner_note": "retain surveyed-checkpoint hold",
                "review": {"status": "held"},
            },
        },
        store,
    ).to_dict()
    for kind in ["asset", "product"]:
        store.related_record_writes.save(
            canonical_id,
            {
                ("asset_id" if kind == "asset" else "product_name"): "retained-" + kind,
                "dataset_id": canonical_id,
                "note": "unchanged",
            },
            kind=kind,
        )
    related = {
        kind: store.related_record_queries.load(canonical_id, kind=kind)
        for kind in ["asset", "product"]
    }
    stac_before = {p: p.read_bytes() for p in store.layout.stac_items_dir.rglob("*.json")}

    result = register_published_sorted_odm_products(
        report, store, public_asset_probe=lambda _: public
    )

    assert store.dataset_queries.load(canonical_id).to_dict() == source
    assert all(
        store.related_record_queries.load(canonical_id, kind=k) == v
        for k, v in related.items()
    )
    assert all(p.read_bytes() == v for p, v in stac_before.items())
    assert report == frozen_report
    physical = [
        v.dataset_id for v in store.dataset_queries.list() if v.asset_class == asset_class
    ]
    assert physical == [canonical_id]
    assert result["source_registration"]["registered_dataset_ids"] == []
    assert result["source_registration"]["skipped_sets"] == [
        {"set_id": logical_id, "reason": "cataloged_physical_source"}
    ]
    if public:
        product = store.dataset_queries.load(
            report["orthomosaic_products"][0]["dataset_id"]
        ).to_dict()
        assert product["derived_from"] == [canonical_id]
        assert product["source_set_id"] == logical_id
        assert product["source_metadata"]["source_inputs"] == [
            {"dataset_id": canonical_id, "set_prefix": row["set_prefix"].rstrip("/")}
        ]
        assert product["storage_uri"] == report["orthomosaic_products"][0]["storage_uri"]
    else:
        assert result["registered_orthomosaic_dataset_ids"] == []


def test_cached_source_ambiguity_rejects_before_any_catalog_write(tmp_path) -> None:
    """A duplicated physical URI cannot create a logical alias or mutate prior records."""

    metadata = _metadata_report()
    row = metadata["set_validation"]["sets"][0]
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=row["relative_set_path"]
    )
    frozen_report = copy.deepcopy(report)
    store = CatalogStore.from_path(tmp_path / "catalog")
    for source_id in ["canonical-source", "duplicate-source"]:
        _register_physical_test_source(store, source_id, row["set_prefix"])
    before = {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()}

    with pytest.raises(ValueError, match="source prefix has 2 catalog records"):
        register_published_sorted_odm_products(
            report, store, public_asset_probe=lambda _: True
        )

    assert {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()} == before
    assert report == frozen_report


@pytest.mark.parametrize("other_class", ["drone_rgb_image", "derived_raster"])
def test_cached_source_lookup_keeps_asset_class_in_identity(tmp_path, other_class) -> None:
    """A shared URI from another asset class does not supply a physical source ID."""

    metadata = _metadata_report()
    row = metadata["set_validation"]["sets"][0]
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=row["relative_set_path"]
    )
    store = CatalogStore.from_path(tmp_path / "catalog")
    _register_physical_test_source(store, "other-class", row["set_prefix"])
    other = store.dataset_queries.load("other-class").to_dict()
    other["asset_class"] = other_class
    register_dataset(other, store)
    frozen = store.dataset_queries.load("other-class").to_dict()

    result = register_published_sorted_odm_products(
        report, store, public_asset_probe=lambda _: True
    )

    assert store.dataset_queries.load("other-class").to_dict() == frozen
    logical_id = report["sets"][0]["set_id"]
    assert result["source_registration"]["registered_dataset_ids"] == [logical_id]
    product = store.dataset_queries.load(report["orthomosaic_products"][0]["dataset_id"])
    assert product.data["derived_from"] == [logical_id]


def test_cached_source_ambiguity_blocks_an_earlier_new_source_write(tmp_path) -> None:
    """Every cached physical source is checked before the first registration write."""

    metadata = _metadata_report()
    row = metadata["set_validation"]["sets"][0]
    report = build_sorted_odm_pipeline_report(
        metadata, selected_set_id=row["relative_set_path"]
    )
    new = copy.deepcopy(report["sets"][0])
    new.update(set_id="new-source", dataset_id="new-source")
    new["sorting_candidate"].update(
        destination_prefix="IHV/SORTED/new-source/",
        destination_uri="s3://ihv-cenic/IHV/SORTED/new-source/",
    )
    report["sets"].insert(0, new)
    store = CatalogStore.from_path(tmp_path / "catalog")
    for source_id in ["canonical-source", "duplicate-source"]:
        _register_physical_test_source(store, source_id, row["set_prefix"])
    before = {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()}

    with pytest.raises(ValueError, match="source prefix has 2 catalog records"):
        register_published_sorted_odm_products(
            report, store, public_asset_probe=lambda _: True
        )

    assert {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()} == before
