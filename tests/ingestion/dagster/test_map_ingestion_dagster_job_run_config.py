"""Dagster validation and smoke job run-config regressions."""

from __future__ import annotations

import pytest

from ingestion.dagster.dagster_run_config import (
    map_cluster_smoke_run_config,
    map_validation_reports_run_config,
)
from ingestion.dagster.dagster_sorted_media_defaults import (
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
)
from tests.support.map_ingestion_dagster_test_support import (
    dagster_op_config,
    dagster_op_names,
)


def test_validation_reports_job_is_zero_config_ready() -> None:
    """The Dagster validation job should be launchable directly from the UI."""

    run_config = map_validation_reports_run_config()

    assert dagster_op_names(run_config) == {
        "operator_review_table",
        "operator_review_unsorted_intake",
        "standalone_sorted_media_metadata_report",
        "standalone_sorted_media_registration",
    }
    sorted_metadata = dagster_op_config(run_config, "standalone_sorted_media_metadata_report")
    unsorted = dagster_op_config(run_config, "operator_review_unsorted_intake")
    registration = dagster_op_config(run_config, "standalone_sorted_media_registration")
    review_table = dagster_op_config(run_config, "operator_review_table")
    assert sorted_metadata["output_path"].endswith("sorted-media-metadata-report-full.json")
    assert sorted_metadata["parse_sidecar_content"] is True
    assert sorted_metadata["parse_embedded_gps_content"] is True
    assert sorted_metadata["boundary_source"] == "postgis://gis/map_catalog_boundaries"
    assert sorted_metadata["max_embedded_gps_files_per_set"] == 0
    assert sorted_metadata["max_embedded_gps_sets"] == 0
    assert sorted_metadata["embedded_gps_sample_every"] == 1
    assert sorted_metadata["skip_embedded_gps_when_sidecar_points"] is True
    assert sorted_metadata["embedded_gps_cache_root"].endswith("/cache/embedded-gps")
    assert sorted_metadata["set_report_cache_root"].endswith("/cache/sorted-set-reports")
    assert sorted_metadata["record_extractor_outputs"] is False
    assert sorted_metadata["extractor_local_root"] == ""
    assert unsorted["output_path"].endswith("unsorted-media-intake-full.json")
    assert unsorted["max_sets"] == 0
    assert unsorted["max_sidecar_bytes"] == 8_000_000
    assert unsorted["parse_embedded_gps_content"] is True
    assert unsorted["max_embedded_gps_files_per_set"] == 0
    assert unsorted["max_embedded_gps_sets"] == 0
    assert unsorted["max_embedded_gps_media_bytes"] == 0
    assert unsorted["embedded_gps_sample_every"] == 1
    assert unsorted["skip_embedded_gps_when_sidecar_points"] is True
    assert unsorted["embedded_gps_cache_root"].endswith("/cache/embedded-gps")
    assert unsorted["set_report_cache_root"].endswith("/cache/unsorted-set-reports")
    assert unsorted["record_extractor_outputs"] is False
    assert unsorted["extractor_local_root"] == ""
    assert registration["store_root"].endswith("sorted-validation-catalog")
    assert registration["max_sets"] == 0
    assert registration["store_kind"] == "local"
    assert review_table["output_base_path"].endswith("unsorted-media-review-table")


def test_cluster_smoke_job_is_bounded_and_non_destructive() -> None:
    """The cluster smoke job should exercise the pipeline without broad writes."""

    run_config = map_cluster_smoke_run_config()

    assert dagster_op_names(run_config) == {
        "operator_review_table",
        "operator_review_unsorted_intake",
        "standalone_sorted_media_registration",
    }
    unsorted = dagster_op_config(run_config, "operator_review_unsorted_intake")
    registration = dagster_op_config(run_config, "standalone_sorted_media_registration")
    review_table = dagster_op_config(run_config, "operator_review_table")
    assert unsorted["output_path"].endswith("cluster-smoke-unsorted-intake.json")
    assert unsorted["max_sets"] == 125
    assert unsorted["parse_sidecar_content"] is True
    assert unsorted["parse_embedded_gps_content"] is False
    assert unsorted["record_extractor_outputs"] is False
    assert unsorted["extractor_local_root"] == ""
    assert registration["store_root"].endswith("cluster-smoke-sorted-catalog")
    assert registration["max_sets"] == 1
    assert registration["store_kind"] == "local"
    assert review_table["output_base_path"].endswith("cluster-smoke-unsorted-review-table")


def test_validation_reports_keep_local_catalog_when_live_registration_is_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validation reports should not inherit live sorted-registration defaults."""

    monkeypatch.setitem(
        SORTED_MEDIA_REGISTRATION_DEFAULTS,
        "store_kind",
        "live",
    )

    run_config = map_validation_reports_run_config()
    registration = dagster_op_config(run_config, "standalone_sorted_media_registration")

    assert registration["store_kind"] == "local"
    assert registration["store_root"].endswith("sorted-validation-catalog")
