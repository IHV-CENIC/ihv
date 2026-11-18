"""Regression coverage for the canonical operational S3 URI parser."""

from __future__ import annotations

from pathlib import Path

import pytest

from storage.s3.s3_uri import is_s3_uri, parse_s3_uri, s3_uri


REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("uri", "expected"),
    (
        ("s3://ihv-cenic/report.json", True),
        ("S3://ihv-cenic/report.json", False),
        (None, False),
    ),
)
def test_is_s3_uri_preserves_transport_classification(
    uri: str | None,
    expected: bool,
) -> None:
    """Operational transports share the case-sensitive S3 scheme contract."""

    assert is_s3_uri(uri) is expected


def test_s3_uri_constructs_bucket_key_locations() -> None:
    """The shared owner constructs report URIs without inventing a missing bucket."""

    assert s3_uri("ihv-cenic", "IHV_UPLOAD/example.json") == (
        "s3://ihv-cenic/IHV_UPLOAD/example.json"
    )
    assert s3_uri("", "IHV_UPLOAD/example.json") == "IHV_UPLOAD/example.json"


def test_parse_s3_uri_normalizes_common_operational_inputs() -> None:
    """One owner normalizes the inputs used by map, GIS, sorter, and storage callers."""

    assert parse_s3_uri(" S3://ihv-cenic//IHV_UPLOAD/_unsorted/ ") == (
        "ihv-cenic",
        "IHV_UPLOAD/_unsorted",
    )
    assert parse_s3_uri(
        "s3://ihv-cenic/IHV_UPLOAD/_watch/",
        preserve_trailing_slash=True,
    ) == ("ihv-cenic", "IHV_UPLOAD/_watch/")


@pytest.mark.parametrize("uri", ("bucket/prefix", "s3:///prefix"))
def test_parse_s3_uri_rejects_missing_scheme_or_bucket(uri: str) -> None:
    """Malformed input fails before an operational caller reaches an S3 client."""

    with pytest.raises(ValueError):
        parse_s3_uri(uri)


def test_operational_modules_do_not_restore_local_s3_uri_parsers() -> None:
    """Keep the direct parser owner from regressing into per-subsystem facades."""

    for relative_path in (
        "ingestion/sorter/runtime_s3.py",
        "GIS/scripts/ugcs_route_sources.py",
        "storage/scripts/align_local_sorted_to_s3_inventory.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "def parse_s3_uri" not in source

    assert not (REPO_ROOT / "ingestion/s3_paths.py").exists()
    review_operations = (
        REPO_ROOT / "ingestion/review/review_action_s3_operations.py"
    ).read_text(encoding="utf-8")
    assert "def _bucket_from_s3_uri" not in review_operations


def test_operational_modules_reuse_shared_s3_uri_construction() -> None:
    """Keep URI rendering out of map, GIS, sorter, and storage-operation owners."""

    for relative_path in (
        "GIS/scripts/ugcs_route_sources.py",
        "ingestion/sorter/s3_media_localization.py",
        "ingestion/dagster/dagster_artifact_s3.py",
        "ingestion/dagster/dagster_registration_preview.py",
        "ingestion/media/embedded_gps_s3.py",
        "ingestion/media/extractor_s3_materialization.py",
        "ingestion/media/metadata_report_files.py",
        "ingestion/review/review_action_candidate_updates.py",
        "ingestion/storage/s3_text_objects.py",
        "ingestion/sorting/single_block_source_grouping.py",
        "ingestion/sorting/sorted_mismatch_execution.py",
        "ingestion/sorting/sorted_paths.py",
        "ingestion/sorting/sorting_approval_candidates.py",
        "ingestion/sorting/sorting_rollback_operations.py",
        "ingestion/intake/unsorted_sorting_candidate.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "from storage.s3.s3_uri import" in source
        assert 'f"s3://{' not in source
