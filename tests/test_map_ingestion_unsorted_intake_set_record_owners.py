"""Regression coverage for direct unsorted-intake set-record ownership."""

from __future__ import annotations

from map.ingestion import unsorted_intake_set_record_analysis
from map.ingestion import unsorted_intake_set_record_files
from map.ingestion import unsorted_intake_set_records


def test_set_record_assembler_keeps_file_enrichment_and_analysis_direct() -> None:
    """The envelope assembler must not grow back its extracted implementation details."""

    assert unsorted_intake_set_records.__all__ == ["build_set_record"]
    for name in (
        "SetRecordAnalysis",
        "analyze_set_record",
        "attach_extractor_outputs",
        "embedded_gps_points",
        "file_record",
        "sidecar_gps_points",
        "SpatialCaptureContext",
    ):
        assert name not in unsorted_intake_set_records.__dict__


def test_set_record_direct_owners_expose_only_their_respective_contracts() -> None:
    """Enrichment and derived evidence each retain a narrow explicit surface."""

    assert unsorted_intake_set_record_files.__all__ == ["build_set_files"]
    assert unsorted_intake_set_record_analysis.__all__ == [
        "SetRecordAnalysis",
        "analyze_set_record",
    ]
    for name in (
        "SetRecordOptions",
        "latest_timestamp",
        "set_altitude_summary",
        "build_sorting_candidate",
    ):
        assert name not in unsorted_intake_set_record_files.__dict__
    for name in (
        "SetRecordOptions",
        "attach_extractor_outputs",
        "file_record",
        "mark_embedded_gps_skipped_for_sidecars",
    ):
        assert name not in unsorted_intake_set_record_analysis.__dict__
