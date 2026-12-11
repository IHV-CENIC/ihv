"""Source reconciliation must catch drift without claiming copied-file proof."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from storage.recovery.compare_s3_inventories import compare_inventories, main


def write_inventory(path: Path, rows: list[tuple[int, str, str]]) -> Path:
    """Write the existing inventory producer's size/ETag/key CSV format."""

    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)
    return path


def test_same_count_and_bytes_still_reports_all_identity_changes(tmp_path: Path) -> None:
    """Exit 1 and report each key change even when object count and bytes match."""
    before = write_inventory(
        tmp_path / "before.csv",
        [(2, "old", "IHV_UPLOAD/change"), (3, "gone", "IHV_UPLOAD/remove")],
    )
    after = write_inventory(
        tmp_path / "after.csv",
        [(3, "new", "IHV_UPLOAD/add"), (2, "replacement", "IHV_UPLOAD/change")],
    )
    output = tmp_path / "report.json"
    assert (
        main(
            [
                "--before",
                str(before),
                "--after",
                str(after),
                "--prefix",
                "IHV_UPLOAD/",
                "--output",
                str(output),
            ]
        )
        == 1
    )
    report = json.loads(output.read_text())
    assert report["summary"] == {"unchanged": 0, "added": 1, "removed": 1, "changed": 1}
    assert report["before"]["bytes"] == report["after"]["bytes"] == 5
    assert report["changed"][0]["before"] == {"size": 2, "etag": "old"}
    assert report["changed"][0]["after"] == {"size": 2, "etag": "replacement"}
    assert not report["source_metadata_matches"]
    assert not report["destination_content_verified"]


def test_reordered_quoted_keys_and_multipart_etags_match_without_content_proof(
    tmp_path: Path,
) -> None:
    """Match reordered rows, quoted keys, and multipart ETags but claim no content proof."""
    rows = [(5, '"abc-2"', 'IHV_UPLOAD/a,"b\nimage'), (8, "def", "IHV_UPLOAD/z")]
    before = write_inventory(tmp_path / "before.csv", rows)
    after = write_inventory(tmp_path / "after.csv", list(reversed(rows)))
    report = compare_inventories(before, after, prefix="IHV_UPLOAD/")
    assert report["summary"] == {"unchanged": 2, "added": 0, "removed": 0, "changed": 0}
    assert report["source_metadata_matches"]
    assert not report["destination_content_verified"]
    assert report["before"]["sha256"] == hashlib.sha256(before.read_bytes()).hexdigest()
    assert report["after"]["sha256"] == hashlib.sha256(after.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    "rows",
    [
        [(1, "abc", "IHV_UPLOAD/x"), (1, "abc", "IHV_UPLOAD/x")],
        [(1, "abc", "IHV_UPLOAD_OTHER/x")],
        [(-1, "abc", "IHV_UPLOAD/x")],
        [(1, "", "IHV_UPLOAD/x")],
    ],
)
def test_invalid_inventory_cannot_publish_a_success_report(tmp_path: Path, rows) -> None:
    """Exit 2 with no report for a duplicate, off-prefix, negative-size, or empty-ETag row."""
    before = write_inventory(tmp_path / "before.csv", [(1, "abc", "IHV_UPLOAD/x")])
    after = write_inventory(tmp_path / "after.csv", rows)
    output = tmp_path / "report.json"
    assert (
        main(
            [
                "--before",
                str(before),
                "--after",
                str(after),
                "--prefix",
                "IHV_UPLOAD/",
                "--output",
                str(output),
            ]
        )
        == 2
    )
    assert not output.exists()


def test_empty_after_inventory_reports_every_removed_object(tmp_path: Path) -> None:
    """Report each object as removed when the later inventory is empty."""
    before = write_inventory(tmp_path / "before.csv", [(1, "abc", "IHV_UPLOAD/x")])
    after = write_inventory(tmp_path / "after.csv", [])
    report = compare_inventories(before, after, prefix="IHV_UPLOAD/")
    assert report["summary"]["removed"] == 1
    assert not report["source_metadata_matches"]


@pytest.mark.parametrize(
    "payload", ["1,etag\n", "bad,etag,IHV_UPLOAD/x\n", '1,etag,"IHV_UPLOAD/x\n']
)
def test_bad_csv_cannot_publish_a_report(tmp_path: Path, payload: str) -> None:
    """Exit 2 with no report for a row with bad columns, a bad size, or bad quoting."""
    before = write_inventory(tmp_path / "before.csv", [(1, "abc", "IHV_UPLOAD/x")])
    after = tmp_path / "after.csv"
    after.write_text(payload)
    output = tmp_path / "report.json"
    assert (
        main(
            [
                "--before",
                str(before),
                "--after",
                str(after),
                "--prefix",
                "IHV_UPLOAD/",
                "--output",
                str(output),
            ]
        )
        == 2
    )
    assert not output.exists()


def test_cli_matching_metadata_keeps_destination_content_unverified(tmp_path: Path) -> None:
    """Exit 0 on matching metadata but keep destination content marked as not verified."""
    inventory = write_inventory(tmp_path / "inventory.csv", [(0, "empty", "IHV_UPLOAD/x")])
    output = tmp_path / "report.json"
    assert (
        main(
            [
                "--before",
                str(inventory),
                "--after",
                str(inventory),
                "--prefix",
                "IHV_UPLOAD/",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    report = json.loads(output.read_text())
    assert report["source_metadata_matches"]
    assert not report["destination_content_verified"]


def test_incomplete_inventory_and_ambiguous_prefix_are_rejected(tmp_path: Path) -> None:
    """Reject a ``.tmp`` inventory and a prefix that does not end with a slash."""
    incomplete = write_inventory(tmp_path / "before.csv.tmp", [])
    with pytest.raises(ValueError, match="not complete"):
        compare_inventories(incomplete, incomplete, prefix="IHV_UPLOAD/")
    with pytest.raises(ValueError, match="end with a slash"):
        compare_inventories(incomplete, incomplete, prefix="IHV_UPLOAD")


def test_output_cannot_replace_an_input_through_temporary_path(tmp_path: Path) -> None:
    """Refuse an output whose temporary path is an input, and keep that input unchanged."""
    before = write_inventory(tmp_path / "report.json.tmp", [(1, "abc", "IHV_UPLOAD/x")])
    after = write_inventory(tmp_path / "after.csv", [])
    original = before.read_bytes()
    with pytest.raises(SystemExit) as failure:
        main(
            [
                "--before",
                str(before),
                "--after",
                str(after),
                "--prefix",
                "IHV_UPLOAD/",
                "--output",
                str(tmp_path / "report.json"),
            ]
        )
    assert failure.value.code == 2
    assert before.read_bytes() == original
