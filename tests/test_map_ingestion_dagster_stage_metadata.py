"""Tests for shared Dagster report-stage materialization metadata."""

from __future__ import annotations

import pytest


def test_report_stage_metadata_projects_the_canonical_output() -> None:
    """The shared adapter should preserve the path, summary, and Markdown preview."""

    pytest.importorskip("dagster")
    from ingestion.dagster.dagster_stage_metadata import report_stage_metadata

    metadata = report_stage_metadata(
        {
            "output_path": "/tmp/report.json",
            "summary": {"record_count": 2},
        },
        "# Report preview",
    )

    assert {name: value.value for name, value in metadata.items()} == {
        "output_path": "/tmp/report.json",
        "summary": {"record_count": 2},
        "preview": "# Report preview",
    }


def test_report_stage_metadata_has_a_narrow_export_and_requires_stage_fields() -> None:
    """The owner should expose one operation and reject incomplete stage payloads."""

    pytest.importorskip("dagster")
    from ingestion.dagster import dagster_stage_metadata
    from ingestion.dagster.dagster_stage_metadata import report_stage_metadata

    assert dagster_stage_metadata.__all__ == ["report_stage_metadata"]
    for private_dependency in ("Any", "Mapping", "MetadataValue"):
        assert private_dependency not in dagster_stage_metadata.__dict__
    with pytest.raises(KeyError, match="summary"):
        report_stage_metadata({"output_path": "/tmp/report.json"}, "# Preview")
