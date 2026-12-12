"""Tests for the report-to-dataset metadata owner."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

from ingestion.workflows import stac_registrar


def test_assigned_unsorted_source_retains_actual_storage_prefix(monkeypatch) -> None:
    """A reviewed block assignment must not invent a sorted source location."""

    prefix = "IHV_UPLOAD/_unsorted/M3M/DJI_202607031213_003/"
    metadata = _registered_metadata(
        monkeypatch,
        {
            "dataset_id": "drone-multispectral-20260703-p-dji-202607031213-003",
            "set_id": "drone-multispectral-20260703-p-dji-202607031213-003",
            "relative_set_path": prefix.rstrip("/"),
            "asset_class": "drone_multispectral",
            "modality": "multispectral",
            "sorting_candidate": {
                "status": "ready",
                "block_id": "P",
                "capture_date": "2026-07-03",
                "destination_uri": "s3://ihv-cenic/" + prefix,
                "source": "m3m",
                "set_name": "DJI_202607031213_003",
            },
            "extracted_metadata": {},
        },
        bucket="ihv-cenic",
        report_uri="s3://ihv-cenic/reviewed-plan.json",
    )

    assert metadata is not None
    assert metadata["block_id"] == "P"
    assert metadata["storage_uri"] == "s3://ihv-cenic/" + prefix
    assert metadata["ihv_storage_prefix"] == prefix


def test_registration_preserves_optional_dataset_evidence(monkeypatch) -> None:
    """The enrichment owner should retain geometry priority and optional catalog evidence."""

    capture_path = {"type": "LineString", "coordinates": [[0.0, 0.0], [1.0, 1.0]]}
    footprint = {
        "type": "Polygon",
        "coordinates": [[[0.0, 0.0], [1.0, 0.0], [0.0, 0.0]]],
    }
    planned_job = {
        "set_id": "m3m-001",
        "product_name": "ndvi-cog",
        "destination_uri": "s3://ihv-cenic/derived/ndvi.tif",
    }

    enrichment = _enriched_metadata(
        monkeypatch,
        asset_class="drone_multispectral",
        extracted={
            "i360_segment_group": {
                "catalog_group_id": "group-1",
                "catalog_group_kind": "i360_adjacent_segments",
                "segment_count": 2,
                "member_index": 1,
                "member_set_ids": ["set-a", "set-b"],
                "member_relative_set_paths": ["a", "b"],
            },
            "i360_embedded_metadata": {"record_count": 1},
        },
        capture_geometry={
            "capture_path": capture_path,
            "footprint": footprint,
            "point": {"type": "Point", "coordinates": [0.5, 0.5]},
        },
        spatial_assignment={
            "assignment_confidence": "high",
            "route_id": "route-1",
        },
        planned_jobs=[planned_job],
    )

    assert enrichment["capture_path"] == capture_path
    assert enrichment["footprint"] == footprint
    assert enrichment["geometry"] == footprint
    assert enrichment["assignment_confidence"] == "high"
    assert enrichment["route_id"] == "route-1"
    assert enrichment["catalog_group_id"] == "group-1"
    assert enrichment["catalog_group_member_paths"] == ["a", "b"]
    assert enrichment["i360_embedded_metadata"] == {"record_count": 1}
    assert enrichment["planned_derivative_jobs"] == [planned_job]
    assert enrichment["vegetation_index_products"] == [
        {
            "destination_uri": "s3://ihv-cenic/derived/ndvi.tif",
            "product_name": "ndvi-cog",
            "source_set_id": "m3m-001",
        }
    ]


def test_registration_reuses_existing_multispectral_product_links(monkeypatch) -> None:
    """Existing vegetation links should remain a multispectral-only fallback."""

    existing = [{"destination_uri": "s3://ihv-cenic/derived/existing-ndvi.tif"}]

    enrichment = _enriched_metadata(
        monkeypatch,
        asset_class="drone_multispectral",
        extracted={"vegetation_index_products": existing},
        capture_geometry={},
        spatial_assignment={},
        planned_jobs=[],
    )
    rgb_enrichment = _enriched_metadata(
        monkeypatch,
        asset_class="drone_rgb_image",
        extracted={"vegetation_index_products": existing},
        capture_geometry={},
        spatial_assignment={},
        planned_jobs=[],
    )

    assert enrichment["vegetation_index_products"] == existing
    assert "vegetation_index_products" not in rgb_enrichment


def test_registration_groups_only_matching_valid_derivative_rows(monkeypatch) -> None:
    """Keep valid matching jobs and omit malformed or unrelated rows."""

    metadata = _enriched_metadata(
        monkeypatch,
        asset_class="drone_rgb_image",
        extracted={},
        capture_geometry={},
        spatial_assignment={},
        planned_jobs=[
            {"set_id": "m3m-001", "product_name": "cog"},
            {"set_id": "m3m-001", "product_name": "thumbnail"},
            {"set_id": "another-set", "product_name": "cog"},
            {"product_name": "missing-set"},
            "invalid-row",
        ],
    )
    assert metadata["planned_derivative_jobs"] == [
        {"set_id": "m3m-001", "product_name": "cog"},
        {"set_id": "m3m-001", "product_name": "thumbnail"},
    ]


def test_stac_registrar_exposes_only_registration_operations() -> None:
    """Catalog registration should not re-export report metadata implementation helpers."""

    module = import_module("ingestion.workflows.stac_registrar")

    assert module.__all__ == [
        "register_report_stac_items",
        "register_report_stac_items_from_path",
    ]
    assert not hasattr(module, "build_dataset_metadata")
    assert not hasattr(module, "group_derivative_jobs_by_set")


def test_complete_registration_has_one_direct_owner() -> None:
    """Keep intermediate metadata stages private to complete registration."""

    assert not hasattr(stac_registrar, "build_dataset_metadata_enrichment")
    assert not Path("ingestion/stac_dataset_metadata.py").exists()
    assert not Path("ingestion/stac_dataset_enrichment.py").exists()


def _enriched_metadata(
    monkeypatch, *, asset_class, extracted, capture_geometry, spatial_assignment, planned_jobs
):
    """Capture complete registration metadata at the existing catalog-writer seam."""

    return _registered_metadata(
        monkeypatch,
        {
            "set_id": "m3m-001",
            "asset_class": asset_class,
            "modality": "rgb",
            "sorting_candidate": {
                "status": "ready",
                "capture_date": "2026-10-22",
                "source": "m3m",
                "destination_prefix": "IHV/SORTED/BLOCKS/H4/2026-10-22/m3m/set/",
            },
            "extracted_metadata": {
                **extracted,
                "capture_geometry": capture_geometry,
                "spatial_assignment": spatial_assignment,
            },
        },
        jobs=planned_jobs,
    )


def _registered_metadata(monkeypatch, item, *, bucket="ihv-cenic", jobs=(), report_uri=None):
    """Read projected metadata through a successful complete registration call."""

    captured = []

    def register(metadata, _store):
        """Record the catalog-writer input and return its stable dataset identity."""
        captured.append(metadata)
        return SimpleNamespace(dataset_id=metadata["dataset_id"])

    monkeypatch.setattr(stac_registrar, "register_dataset", register)
    result = stac_registrar.register_report_stac_items(
        {"source": {"bucket": bucket}, "sets": [item], "derivative_jobs": jobs},
        object(),
        report_uri=report_uri,
    )
    assert result["summary"]["registered_dataset_count"] == 1
    return captured[0]
