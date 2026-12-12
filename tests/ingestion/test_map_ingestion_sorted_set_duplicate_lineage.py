"""Tests for sorted capture duplicate and lineage classification."""

from __future__ import annotations

from ingestion.contracts import report_sets
from ingestion.sorting import sorted_combination_lineage
from ingestion.sorting.set_validation import duplicate_lineage as sorted_set_duplicate_lineage
from ingestion.contracts.report_sets import report_file_name
from ingestion.sorting.set_validation.duplicate_lineage import annotate_sorted_set_duplicates


def test_lineage_owners_share_report_file_name_projection() -> None:
    """Use one report-field owner for explicit and path-derived inventory filenames."""

    assert (
        report_file_name({"file_name": " marker.txt ", "relative_path": "nested/fallback.txt"})
        == "marker.txt"
    )
    assert report_file_name({"file_name": "   ", "relative_path": "nested/fallback.txt"}) == (
        "fallback.txt"
    )
    assert report_file_name({"file_name": False, "relative_path": "nested/fallback.txt"}) == (
        "fallback.txt"
    )
    assert "report_file_name" in report_sets.__all__
    assert sorted_combination_lineage._report_file_name is report_file_name
    assert sorted_set_duplicate_lineage._report_file_name is report_file_name
    assert not hasattr(sorted_combination_lineage, "_file_name")
    assert not hasattr(sorted_set_duplicate_lineage, "_file_name")


def test_identical_cross_block_inventories_are_true_duplicates() -> None:
    """Same source/date/set plus exact path/size inventory is a true duplicate finding."""

    records = [_record("Cd"), _record("Ce")]
    files = [
        _file("Cd", "image.JPG", 10, "same-etag"),
        _file("Cd", "flight.MRK", 5, "same-sidecar"),
        _file("Ce", "image.JPG", 10, "same-etag"),
        _file("Ce", "flight.MRK", 5, "same-sidecar"),
    ]

    annotated = annotate_sorted_set_duplicates(records, files)

    assert {
        item["extracted_metadata"]["duplicate_tracking"]["classification"]
        for item in annotated
    } == {"true_duplicate"}
    assert all(item["findings"][-1]["category"] == "duplicate_candidate" for item in annotated)
    assert all(item["findings"][-1]["priority"] == "high" for item in annotated)


def test_multipart_copy_etags_do_not_hide_a_true_duplicate() -> None:
    """Multipart copy layout may change ETags without changing object content."""

    annotated = annotate_sorted_set_duplicates(
        [_record("Cd"), _record("Ce")],
        [
            _file("Cd", "image.JPG", 10, "source-md5"),
            _file("Cd", "flight.OBS", 20, "source-sidecar-md5"),
            _file("Ce", "image.JPG", 10, "multipart-copy-2"),
            _file("Ce", "flight.OBS", 20, "multipart-copy-6"),
        ],
    )

    assert {
        item["extracted_metadata"]["duplicate_tracking"]["classification"]
        for item in annotated
    } == {"true_duplicate"}


def test_split_marker_classifies_repeated_identity_as_tracked_split() -> None:
    """A plaintext split marker prevents intentional siblings looking duplicated."""

    records = [_record("Cd"), _record("Ce")]
    files = [
        _file("Cd", "image-a.JPG", 10, "etag-a"),
        _file("Ce", "image-b.JPG", 11, "etag-b"),
        _file(
            "Cd",
            "_SPLIT SET - from set Cd__2025-12-16__m3m__DJI_005_.txt",
            100,
            "marker",
        ),
    ]

    annotated = annotate_sorted_set_duplicates(records, files)

    assert {
        item["extracted_metadata"]["duplicate_tracking"]["classification"]
        for item in annotated
    } == {"tracked_split"}
    assert all(item["findings"] == [] for item in annotated)


def test_different_unmarked_inventories_are_legacy_split_candidates() -> None:
    """Different media under one identity is untracked lineage, not a true duplicate."""

    annotated = annotate_sorted_set_duplicates(
        [_record("Cd"), _record("Ce")],
        [
            _file("Cd", "image-a.JPG", 10, "etag-a"),
            _file("Ce", "image-b.JPG", 11, "etag-b"),
        ],
    )

    assert {
        item["extracted_metadata"]["duplicate_tracking"]["classification"]
        for item in annotated
    } == {"untracked_legacy_split_candidate"}
    assert all(item["findings"][-1]["priority"] == "medium" for item in annotated)


def _record(block: str) -> dict[str, object]:
    """Build one sorted set record for a block, with its path metadata."""

    parent = f"{block}/2025-12-16/m3m/DJI_202512161124_005"
    return {
        "relative_set_path": parent,
        "path_metadata": {
            "block_id": block,
            "capture_date": "2025-12-16",
            "source": "m3m",
            "set_name": "DJI_202512161124_005",
        },
        "extracted_metadata": {},
        "findings": [],
        "status": "ready",
    }


def _file(
    block: str,
    file_name: str,
    size: int,
    etag: str,
) -> dict[str, object]:
    """Build one sorted file entry with a settable size and ETag."""

    parent = f"{block}/2025-12-16/m3m/DJI_202512161124_005"
    return {
        "relative_parent": parent,
        "relative_path": f"{parent}/{file_name}",
        "file_name": file_name,
        "size": size,
        "etag": etag,
    }
