"""Regression coverage for Dagster production and cluster-smoke payload execution."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.dagster.dagster_cluster_smoke import ready_sorting_candidate_ids
from ingestion.dagster.dagster_cluster_smoke_payloads import cluster_smoke_preview
from ingestion.dagster import dagster_production_payloads as payloads
from ingestion.dagster.dagster_production_results import (
    ProductionStageOutputs,
    production_ingestion_result_from_stage_outputs,
)
from ingestion.dagster.dagster_stage_outputs import report_stage_output


def test_cluster_smoke_payload_helpers_are_readable(tmp_path: Path) -> None:
    """Pure cluster-smoke helpers should stay testable outside Dagster."""

    report_path = tmp_path / "unsorted.json"
    report_path.write_text(
        json.dumps(
            {
                "sets": [
                    {
                        "set_id": "ready-one",
                        "sorting_candidate": {"status": "ready"},
                    },
                    {
                        "set_id": "needs-review",
                        "sorting_candidate": {"status": "needs_review"},
                    },
                    {
                        "set_id": "ready-two",
                        "sorting_candidate": {"status": "ready"},
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    assert ready_sorting_candidate_ids(str(report_path), 1) == ["ready-one"]
    assert ready_sorting_candidate_ids(str(report_path), 10) == [
        "ready-one",
        "ready-two",
    ]
    preview = cluster_smoke_preview(
        {
            "approved_set_ids": ["ready-one", "ready-two"],
            "copy_report": {"dry_run_operation_count": 2, "failed_operation_count": 0},
            "review_actions": {"ready_candidate_count": 2},
            "sorted_registration": {
                "registered_count": 1,
                "review_needed_count": 0,
            },
        }
    )

    assert "Map ingestion cluster smoke" in preview
    assert "Approved smoke sets: 2" in preview
    assert "Dry-run copy operations: 2" in preview


def test_production_ingestion_payload_writes_intermediate_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each stage payload passes its report path and settings to the next builder."""

    intake_path = tmp_path / "intake.json"
    intake_path.write_text(json.dumps({"sets": []}), encoding="utf-8")
    config = {
        "spatial_report_output_path": str(tmp_path / "spatial.json"),
        "asset_organization_output_path": str(tmp_path / "organized.json"),
        "derivative_report_output_path": str(tmp_path / "derivatives.json"),
        "storage_location_report_output_path": str(tmp_path / "storage.json"),
        "stac_registration_report_output_path": str(tmp_path / "registered.json"),
        "publish_report_output_path": str(tmp_path / "publish.json"),
        "boundary_source": "postgis://gis/map_catalog_boundaries",
        "sorted_prefix": "IHV/SORTED/BLOCKS",
        "asset_root": "IHV",
        "store_root": str(tmp_path / "catalog"),
        "store_kind": "local",
        "max_register_sets": 2,
        "catalog_only": True,
    }
    seen: dict[str, object] = {}

    def fake_spatial(report_path, *, boundary_source, sorted_prefix):
        seen["spatial"] = (str(report_path), boundary_source, sorted_prefix)
        return {
            "summary": {
                "spatial_classification": {"ready_set_count": 1},
            },
            "sets": [],
        }

    def fake_organize(report_path, *, root):
        seen["organize"] = (str(report_path), root)
        return {
            "summary": {
                "asset_organization": {"organized_set_count": 1},
            },
            "sets": [],
        }

    def fake_derivatives(report_path):
        seen["derivatives"] = str(report_path)
        return {
            "summary": {
                "derivative_generation": {"planned_job_count": 3},
            },
            "sets": [],
        }

    def fake_storage(report_path):
        seen["storage"] = str(report_path)
        return {
            "summary": {
                "raw_file_count": 2,
                "processed_location_count": 3,
            }
        }

    def fake_register(report_path, store, *, max_sets):
        seen["register"] = (str(report_path), store.root, max_sets)
        return {
            "summary": {
                "registered_dataset_count": 1,
                "skipped_set_count": 0,
            },
            "registered_dataset_ids": ["dataset-one"],
        }

    def fake_publish(report, store, *, catalog_only, report_uri):
        seen["publish"] = (
            report["registered_dataset_ids"],
            store.root,
            catalog_only,
            report_uri,
        )
        return {
            "summary": {
                "published_dataset_count": 0,
                "catalog_only_dataset_count": 1,
                "skipped_dataset_count": 0,
            },
            "catalog_only_dataset_ids": ["dataset-one"],
        }

    monkeypatch.setattr(
        "ingestion.intake.spatial_classifier.build_spatial_classification_report",
        fake_spatial,
    )
    monkeypatch.setattr(
        "ingestion.intake.asset_organizer.build_asset_organization_report",
        fake_organize,
    )
    monkeypatch.setattr(
        "ingestion.workflows.derivative_planning.build_derivative_generation_report",
        fake_derivatives,
    )
    monkeypatch.setattr(
        "ingestion.storage.storage_locations.build_storage_location_report",
        fake_storage,
    )
    monkeypatch.setattr(
        "ingestion.workflows.stac_registrar.register_report_stac_items_from_path",
        fake_register,
    )
    monkeypatch.setattr(
        "ingestion.workflows.publish_service.apply_publish_report",
        fake_publish,
    )

    spatial = payloads.spatial_classification_report_output(
        config, intake_report_path=str(intake_path)
    )
    organized = payloads.asset_organization_report_output(
        config, spatial_report_path=str(spatial[0])
    )
    derivatives = payloads.derivative_generation_report_output(
        config, organized_report_path=str(organized[0])
    )
    storage = payloads.storage_location_report_output(
        config, derivative_report_path=str(derivatives[0])
    )
    registration = payloads.stac_registration_report_output(
        config, derivative_report_path=str(derivatives[0])
    )
    publish = payloads.publish_report_output(config, registration_report=registration[1])
    result = production_ingestion_result_from_stage_outputs(
        config,
        ProductionStageOutputs(
            intake_report_path=str(intake_path),
            spatial=report_stage_output(*spatial),
            organization=report_stage_output(*organized),
            derivative=report_stage_output(*derivatives),
            storage=report_stage_output(*storage),
            registration=report_stage_output(*registration),
            publish=report_stage_output(*publish),
        ),
    )

    assert seen == {
        "spatial": (
            str(intake_path),
            "postgis://gis/map_catalog_boundaries",
            "IHV/SORTED/BLOCKS",
        ),
        "organize": (str(tmp_path / "spatial.json"), "IHV"),
        "derivatives": str(tmp_path / "organized.json"),
        "storage": str(tmp_path / "derivatives.json"),
        "register": (str(tmp_path / "derivatives.json"), tmp_path / "catalog", 2),
        "publish": (
            ["dataset-one"],
            tmp_path / "catalog",
            True,
            str(tmp_path / "registered.json"),
        ),
    }
    assert result["summary"]["derivative_generation"] == {"planned_job_count": 3}
    assert result["summary"]["storage_locations"]["raw_file_count"] == 2
    assert result["summary"]["stac_registration"]["registered_dataset_count"] == 1
    assert result["summary"]["publish"]["catalog_only_dataset_count"] == 1
    assert json.loads((tmp_path / "registered.json").read_text(encoding="utf-8"))[
        "registered_dataset_ids"
    ] == ["dataset-one"]
    assert json.loads((tmp_path / "storage.json").read_text(encoding="utf-8"))["summary"] == {
        "processed_location_count": 3,
        "raw_file_count": 2,
    }
    assert json.loads((tmp_path / "publish.json").read_text(encoding="utf-8"))[
        "catalog_only_dataset_ids"
    ] == ["dataset-one"]
