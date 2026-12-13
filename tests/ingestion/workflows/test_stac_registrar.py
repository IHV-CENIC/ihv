"""Tests for report-based STAC registration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.commands.cli import main as ingestion_main
from ingestion.workflows.stac_registrar import register_report_stac_items
from ingestion.catalog.local.store import CatalogStore


def test_register_report_stac_items_writes_dataset_and_stac_item(tmp_path: Path) -> None:
    """Ready report sets register through the existing catalog/STAC writer."""

    store = CatalogStore.from_path(tmp_path)
    result = register_report_stac_items(
        _prepared_report(),
        store,
        report_uri="/reports/unsorted-media-intake-derivatives.json",
    )

    assert result["summary"] == {
        "by_skip_reason": {"sorting_candidate_not_ready": 1},
        "registered_dataset_count": 1,
        "selected_set_count": 2,
        "skipped_set_count": 1,
    }
    dataset_path = tmp_path / "catalog" / "datasets" / "m3m-2026-03-25-dji-001.json"
    stac_path = (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-drone-multispectral"
        / "m3m-2026-03-25-dji-001.json"
    )
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    stac_item = json.loads(stac_path.read_text(encoding="utf-8"))

    assert dataset["processing_state"] == "registered"
    assert dataset["storage_uri"] == (
        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
    )
    assert [job["product_name"] for job in dataset["planned_derivative_jobs"]] == [
        "cog",
        "ndvi-cog",
    ]
    assert dataset["vegetation_index_products"] == [
        {
            "destination_prefix": (
                "IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/derivatives/ndvi-cog/"
            ),
            "destination_uri": (
                "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/"
                "DJI_202603251450_001/derivatives/ndvi-cog/"
            ),
            "job_id": "m3m-2026-03-25-dji-001::ndvi-cog",
            "product_name": "ndvi-cog",
            "product_type": "ndvi_cog",
            "required_tool": "gdal",
            "source_asset_class": "drone_multispectral",
            "source_prefix": ("IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"),
            "source_set_id": "m3m-2026-03-25-dji-001",
            "source_uri": (
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
            ),
            "status": "planned",
        }
    ]
    assert stac_item["collection"] == "ihv-drone-multispectral"
    assert stac_item["geometry"] == {
        "type": "Polygon",
        "coordinates": [
            [
                [-122.4002, 38.5001],
                [-122.4001, 38.5001],
                [-122.4001, 38.5002],
                [-122.4002, 38.5002],
                [-122.4002, 38.5001],
            ]
        ],
    }
    assert stac_item["properties"]["ihv:route_id"] == ("m3m-2026-03-25-dji-001-capture-path")
    assert (
        stac_item["properties"]["ihv:vegetation_index_products"]
        == dataset["vegetation_index_products"]
    )


def test_register_report_stac_items_preserves_i360_catalog_group_tags(
    tmp_path: Path,
) -> None:
    """Adjacent I360 grouping is catalog metadata, not a sorting/storage rewrite."""

    store = CatalogStore.from_path(tmp_path)
    result = register_report_stac_items(_i360_grouped_report(), store)

    assert result["registered_dataset_ids"] == ["i360-2026-01-07-vid-022"]
    dataset_path = tmp_path / "catalog" / "datasets" / "i360-2026-01-07-vid-022.json"
    stac_path = (
        tmp_path
        / "catalog"
        / "stac"
        / "items"
        / "ihv-i360-row-video"
        / "i360-2026-01-07-vid-022.json"
    )
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    stac_item = json.loads(stac_path.read_text(encoding="utf-8"))
    assert dataset["source_path"] == "I360/DCIM/Camera01/20260107_120100_022"
    assert dataset["storage_uri"] == (
        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"
    )
    assert dataset["catalog_group_id"] == (
        "i360-2026-01-07-20260107-120100-022-20260107-120200-023"
    )
    assert dataset["catalog_group_kind"] == "i360_adjacent_segments"
    assert dataset["catalog_group_member_count"] == 2
    assert dataset["catalog_group_member_index"] == 1
    assert dataset["catalog_group_member_paths"] == [
        "I360/DCIM/Camera01/20260107_120100_022",
        "I360/DCIM/Camera01/20260107_120200_023",
    ]
    assert dataset["i360_embedded_metadata"] == {
        "source_csv": "metadata/I360_EMBEDDED.csv",
        "matched_category": "GPS telemetry",
        "record_count": 1,
        "records": [
            {
                "field_name": "GPS Latitude",
                "category": "GPS telemetry",
                "scope": "per-frame",
                "primary_group": "Insta360",
            }
        ],
    }
    assert (
        stac_item["properties"]["ihv:i360_embedded_metadata"]
        == dataset["i360_embedded_metadata"]
    )


def test_cli_stac_register_writes_result_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
) -> None:
    """The CLI can register ready report sets into a local STAC catalog."""

    report_path = tmp_path / "prepared-report.json"
    output_path = tmp_path / "stac-registration.json"
    store_root = tmp_path / "catalog-store"
    report_path.write_text(json.dumps(_prepared_report()), encoding="utf-8")

    assert (
        ingestion_main(
            [
                "--store-root",
                str(store_root),
                "stac-register",
                "--report",
                str(report_path),
                "--output",
                str(output_path),
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    result = json.loads(output_path.read_text(encoding="utf-8"))
    assert response["output"] == str(output_path)
    assert response["summary"]["registered_dataset_count"] == 1
    assert result["registered_dataset_ids"] == ["m3m-2026-03-25-dji-001"]
    assert (
        store_root
        / "catalog"
        / "stac"
        / "items"
        / "ihv-drone-multispectral"
        / "m3m-2026-03-25-dji-001.json"
    ).exists()


def _prepared_report() -> dict[str, object]:
    """Build one prepared report with the derivative jobs the registrar reads."""

    return {
        "schema_version": 1,
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV_UPLOAD/_unsorted",
            "uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        },
        "derivative_jobs": [
            {
                "destination_prefix": (
                    "IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/derivatives/cog/"
                ),
                "destination_uri": (
                    "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/"
                    "DJI_202603251450_001/derivatives/cog/"
                ),
                "product_name": "cog",
                "product_type": "cog",
                "required_tool": "gdal",
                "set_id": "m3m-2026-03-25-dji-001",
                "status": "planned",
            },
            {
                "destination_prefix": (
                    "IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/derivatives/ndvi-cog/"
                ),
                "destination_uri": (
                    "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/H4/2026-03-25/m3m/"
                    "DJI_202603251450_001/derivatives/ndvi-cog/"
                ),
                "job_id": "m3m-2026-03-25-dji-001::ndvi-cog",
                "product_name": "ndvi-cog",
                "product_type": "ndvi_cog",
                "required_tool": "gdal",
                "set_id": "m3m-2026-03-25-dji-001",
                "source_asset_class": "drone_multispectral",
                "source_prefix": ("IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"),
                "source_uri": (
                    "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                ),
                "status": "planned",
            },
        ],
        "sets": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "relative_set_path": "M3M/DJI_202603251450_001",
                "object_count": 2,
                "total_size": 30,
                "classification": {
                    "asset_class": "drone_multispectral",
                    "confidence": "high",
                    "modality": "multispectral",
                    "reasons": [],
                },
                "sorting_candidate": {
                    "block_id": "H4",
                    "capture_date": "2026-03-25",
                    "destination_prefix": (
                        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_202603251450_001/"
                    ),
                    "set_name": "DJI_202603251450_001",
                    "source": "m3m",
                    "status": "ready",
                },
                "extracted_metadata": {
                    "capture_geometry": {
                        "bbox": [-122.4002, 38.5001, -122.4001, 38.5002],
                        "capture_path": {
                            "coordinates": [
                                [-122.4001, 38.5001],
                                [-122.4002, 38.5002],
                            ],
                            "type": "LineString",
                        },
                        "footprint": {
                            "coordinates": [
                                [
                                    [-122.4002, 38.5001],
                                    [-122.4001, 38.5001],
                                    [-122.4001, 38.5002],
                                    [-122.4002, 38.5002],
                                    [-122.4002, 38.5001],
                                ]
                            ],
                            "type": "Polygon",
                        },
                        "geometry_source": "sidecar_gps",
                        "point_count": 2,
                    },
                    "spatial_assignment": {
                        "assignment_confidence": "high",
                        "block_id": "H4",
                        "route_id": "m3m-2026-03-25-dji-001-capture-path",
                    },
                },
            },
            {
                "set_id": "i360-2026-01-07-vid-022",
                "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
                "classification": {
                    "asset_class": "i360_row_video",
                    "confidence": "needs_review",
                    "modality": "i360",
                    "reasons": [],
                },
                "sorting_candidate": {
                    "capture_date": "2026-01-07",
                    "reasons": ["block assignment requires GPS/GIS classification"],
                    "status": "needs_review",
                },
                "extracted_metadata": {},
            },
        ],
    }


def _i360_grouped_report() -> dict[str, object]:
    """Build one prepared report whose sets are grouped i360 captures."""

    return {
        "schema_version": 1,
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV_UPLOAD/_unsorted",
            "uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
        },
        "sets": [
            {
                "set_id": "i360-2026-01-07-vid-022",
                "relative_set_path": "I360/DCIM/Camera01/20260107_120100_022",
                "object_count": 2,
                "total_size": 55,
                "classification": {
                    "asset_class": "i360_row_video",
                    "confidence": "high",
                    "modality": "i360",
                    "reasons": [],
                },
                "sorting_candidate": {
                    "block_id": "H4",
                    "capture_date": "2026-01-07",
                    "destination_prefix": (
                        "IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"
                    ),
                    "destination_uri": (
                        "s3://ihv-cenic/IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022/"
                    ),
                    "set_name": "20260107_120100_022",
                    "source": "i360",
                    "status": "ready",
                },
                "extracted_metadata": {
                    "capture_geometry": {
                        "geometry_source": "embedded_gps",
                        "point": {
                            "coordinates": [-122.4001, 38.5001],
                            "type": "Point",
                        },
                        "point_count": 1,
                    },
                    "i360_segment_group": {
                        "action": "catalog_group_i360_segments",
                        "catalog_group_id": (
                            "i360-2026-01-07-20260107-120100-022-20260107-120200-023"
                        ),
                        "catalog_group_kind": "i360_adjacent_segments",
                        "grouped_for": "cataloging",
                        "member_index": 1,
                        "member_relative_set_paths": [
                            "I360/DCIM/Camera01/20260107_120100_022",
                            "I360/DCIM/Camera01/20260107_120200_023",
                        ],
                        "member_set_ids": [
                            "i360-2026-01-07-vid-022",
                            "i360-2026-01-07-vid-023",
                        ],
                        "segment_count": 2,
                    },
                    "i360_embedded_metadata": {
                        "source_csv": "metadata/I360_EMBEDDED.csv",
                        "matched_category": "GPS telemetry",
                        "record_count": 1,
                        "records": [
                            {
                                "field_name": "GPS Latitude",
                                "category": "GPS telemetry",
                                "scope": "per-frame",
                                "primary_group": "Insta360",
                            }
                        ],
                    },
                },
            },
        ],
    }


def test_derivative_destination_uris_match_published_prefixes() -> None:
    """Keep split URI literals consistent with the product's actual destination."""
    for job in _prepared_report()["derivative_jobs"]:
        assert job["destination_prefix"].startswith("IHV/PUBLISHED/")
        assert job["destination_uri"] == "s3://ihv-cenic/" + job["destination_prefix"]
