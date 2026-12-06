"""Protect sorted-ODM planning, coverage, public names, and direct workflow configuration."""

from __future__ import annotations

from pathlib import Path

from ingestion.dagster.dagster_sorted_odm_run_config import map_sorted_odm_pipeline_run_config
import ingestion.sorting.sorted_odm_contracts as sorted_odm_contracts
from ingestion.sorting.sorted_odm_planning import build_sorted_odm_pipeline_report
import ingestion.sorting.sorted_odm_planning as sorted_odm_planning
import ingestion.sorting.sorted_odm_publication as sorted_odm_publication
from ingestion.sorting.sorted_odm_registration import register_published_sorted_odm_products
import ingestion.sorting.sorted_odm_registration as sorted_odm_registration
from ingestion.catalog.store import CatalogStore

from tests.support.sorted_odm_pipeline_test_support import (
    _metadata_report,
)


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


def test_odm_product_carries_the_capture_path_of_its_source_set(tmp_path) -> None:
    """The catalog keeps the flight path of the approved source set on its product."""

    metadata = _metadata_report()
    record = metadata["set_validation"]["sets"][0]
    source_id = sorted_odm_contracts.source_dataset_id(record)
    report = build_sorted_odm_pipeline_report(metadata, selected_set_id=source_id)
    assert "capture_path" not in report["orthomosaic_products"][0]

    capture_path = {
        "type": "LineString",
        "coordinates": [[-122.899, 38.454], [-122.897, 38.456]],
    }
    record["extracted_metadata"]["capture_geometry"]["capture_path"] = capture_path
    report = build_sorted_odm_pipeline_report(metadata, selected_set_id=source_id)
    product = report["orthomosaic_products"][0]
    assert product["capture_path"] == capture_path

    store = CatalogStore.from_path(tmp_path / "catalog")
    register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )
    assert (
        store.dataset_queries.load(product["dataset_id"]).data["capture_path"] == capture_path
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
    register_published_sorted_odm_products(
        report,
        store,
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: None,
    )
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
