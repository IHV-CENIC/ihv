"""Tests for Dagster per-set partial report paths."""

from __future__ import annotations

from pathlib import Path

from ingestion.dagster import dagster_report_writers as writers


def test_partial_report_artifact_path_uses_shared_mapping_key(tmp_path: Path) -> None:
    """Per-set fan-out partials should use one shared key/path convention."""

    relative_set_path = "M3M/DCIM/DJI_202606171318/003"

    mapping_key = writers.set_mapping_key(relative_set_path)

    assert mapping_key.startswith("set_M3M_DCIM_DJI_202606171318_003_")
    assert len(mapping_key.rsplit("_", 1)[-1]) == 10
    assert (
        writers.partial_report_artifact_path(
            tmp_path,
            "run-123",
            relative_set_path,
        )
        == tmp_path / "run-123" / f"{mapping_key}.json"
    )
    assert (
        writers.partial_report_artifact_path(
            "s3://ihv-cenic/root/parts",
            "run-123",
            relative_set_path,
        )
        == f"s3://ihv-cenic/root/parts/run-123/{mapping_key}.json"
    )
