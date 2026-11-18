"""Regression coverage for the shared S3 object-metadata normalization owner."""

from __future__ import annotations

from pathlib import Path

import pytest

from storage.s3.s3_object_metadata import (
    is_ignored_s3_object_path,
    is_scannable_s3_object_key,
    normalize_s3_etag,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("value", "expected"),
    (
        (None, ""),
        (False, ""),
        (0, ""),
        ('  "ABCD-3"  ', "ABCD-3"),
        ("", ""),
        ('"etag-1"', "etag-1"),
        ('  "multipart-etag-3"  ', "multipart-etag-3"),
        ("plain-etag", "plain-etag"),
    ),
)
def test_normalize_s3_etag_returns_stable_comparison_values(
    value: object,
    expected: str,
) -> None:
    """Normalize missing, quoted, and already-clean ETags through one contract."""

    assert normalize_s3_etag(value) == expected


@pytest.mark.parametrize(
    "path",
    (
        ".DS_Store",
        "IHV_UPLOAD/_unsorted/.gitkeep",
        "IHV/SORTED/BLOCKS/Cd/set/._DJI_0001.JPG",
    ),
)
def test_ignored_s3_object_paths_cover_repository_and_finder_metadata(path: str) -> None:
    """Treat repository placeholders and Finder sidecars as non-workflow objects."""

    assert is_ignored_s3_object_path(path)
    assert not is_scannable_s3_object_key(path)


def test_scannable_s3_object_keys_require_real_nonempty_paths() -> None:
    """Accept ordinary media keys while rejecting empty or slash-only inventory values."""

    assert is_scannable_s3_object_key("IHV_UPLOAD/_unsorted/set/DJI_0001.JPG")
    assert not is_scannable_s3_object_key("")
    assert not is_scannable_s3_object_key("///")


def test_operational_callers_do_not_restore_local_s3_metadata_helpers() -> None:
    """Keep map, sorter, review-action, and storage callers on the shared direct owner."""

    etag_callers = (
        "storage/recovery/audit_studio_s3_deletions.py",
        "storage/recovery/restore_studio_s3_deletions.py",
        "storage/recovery/restore_s3_recovery_to_local.py",
        "storage/recovery/verify_studio_s3_restoration.py",
        "ingestion/sorting/processed_unsorted_sources.py",
        "ingestion/review/review_action_copy_execution.py",
        "ingestion/review/review_action_s3_operations.py",
        "ingestion/review/review_action_s3_transport.py",
        "ingestion/review/review_action_s3_destinations.py",
        "ingestion/storage/s3_scanner.py",
        "ingestion/sorting/sorted_mismatch_contracts.py",
        "ingestion/sorter/scan_inventory.py",
        "ingestion/sorter/set_reuse.py",
    )
    for relative_path in etag_callers:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "def _clean_etag" not in source
        assert "def _entry_etag" not in source
        assert ".strip('\"')" not in source

    ignored_path_callers = (
        "ingestion/storage/s3_scanner.py",
        "ingestion/sorting/sorted_metadata_report_inventory.py",
        "ingestion/intake/unsorted_intake_sets.py",
        "storage/s3/s3_cli.py",
        "ingestion/sorter/runtime_s3.py",
        "storage/scripts/align_local_sorted_to_s3_folder_structure.py",
        "storage/scripts/align_local_sorted_to_s3_inventory.py",
    )
    for relative_path in ignored_path_callers:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "IGNORED_OBJECT_NAMES" not in source
        assert "IGNORED_OBJECT_PREFIXES" not in source
        assert "def _is_scannable_object" not in source
        assert "def should_ignore" not in source
