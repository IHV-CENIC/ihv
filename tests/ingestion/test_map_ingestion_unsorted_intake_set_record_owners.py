"""Regression coverage for direct unsorted-intake set-record ownership."""

from __future__ import annotations

from ingestion.intake import unsorted_intake_set_record_analysis
from ingestion.intake import unsorted_intake_set_record_files
from ingestion.intake import unsorted_intake_set_records
from ingestion.intake import unsorted_intake_sets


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
        "gps_evidence",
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


def test_unsorted_intake_owners_keep_batching_and_set_construction_separate() -> None:
    """Keep batch iteration separate from per-set extraction and sorting assembly."""

    for name in (
        "group_items_by_key",
        "latest_timestamp",
        "EmbeddedGpsBatchLoader",
        "EmbeddedGpsLoader",
        "ExtractorOutputConfig",
        "attach_extractor_outputs",
        "extractor_outputs_for_key",
        "SidecarLoader",
        "S3MediaObject",
        "assign_points_to_block",
        "candidate_block_id_for_assignment",
        "SpatialCaptureContext",
        "BlockPolygons",
        "build_capture_geometry",
        "build_split_candidate",
        "is_ignored_object_name",
        "embedded_gps_points",
        "gps_evidence",
        "sidecar_gps_points",
        "set_altitude_summary",
        "add_embedded_gps_metadata",
        "mark_embedded_gps_skipped_for_sidecars",
        "group_i360_video_action_sets",
        "annotate_i360_lrv_sidecars",
        "classify_unsorted_files",
        "file_record",
        "build_extracted_metadata",
        "capture_date_for_set",
        "set_id_for_path",
        "set_name_from_path",
        "source_from_path",
        "build_sorting_candidate",
    ):
        assert not hasattr(unsorted_intake_sets, name)
    assert set(unsorted_intake_sets.__all__) == {
        "SetRecordOptions",
        "build_set_records",
        "is_intake_object",
    }
    assert unsorted_intake_set_records.__all__ == ["build_set_record"]
    for name in ("_set_record", "_spatial_assignment"):
        assert name not in unsorted_intake_sets.__dict__
