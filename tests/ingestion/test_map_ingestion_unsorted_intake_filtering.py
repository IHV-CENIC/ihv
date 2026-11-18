"""Tests for unsorted-intake filtering and bounded discovery behavior."""

from __future__ import annotations

import json
from pathlib import Path

from ingestion.intake.unsorted_intake import (
    build_unsorted_media_intake_report,
    discover_unsorted_media_intake_sets,
)
from ingestion.intake.unsorted_intake_options import UnsortedIntakeOptions
from tests.support.map_ingestion_unsorted_report_support import (
    I360_KEY,
    M3M_JPG_KEY,
    M3M_NIR_KEY,
    M3M_SET,
    M3M_SRT_KEY,
    object_lister,
    s3_object,
)


def test_unsorted_intake_filters_successfully_copied_source_objects(
    tmp_path: Path,
) -> None:
    """Accepted sets with copied source objects should disappear from unsorted reports."""

    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {"status": "moved", "source_key": M3M_NIR_KEY, "source_etag": "etag-1"},
                    {"status": "copied", "source_key": M3M_JPG_KEY, "source_etag": "etag-2"},
                    {"status": "copied", "source_key": M3M_SRT_KEY, "source_etag": "etag-3"},
                ]
            }
        ),
        encoding="utf-8",
    )
    objects = [
        s3_object(M3M_NIR_KEY, size=30, etag="etag-1"),
        s3_object(M3M_JPG_KEY, size=20, etag="etag-2"),
        s3_object(M3M_SRT_KEY, size=10, etag="etag-3"),
        s3_object(I360_KEY, size=40, etag="etag-4"),
    ]

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(processed_copy_report_path=str(copy_report)),
        object_lister=object_lister(objects),
    )
    set_paths = discover_unsorted_media_intake_sets(
        UnsortedIntakeOptions(processed_copy_report_path=str(copy_report)),
        object_lister=object_lister(objects),
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [
        "I360/DCIM/Camera01/20260107_120100_022"
    ]
    assert report["summary"]["object_count"] == 1
    assert set_paths == ["I360/DCIM/Camera01/20260107_120100_022"]


def test_unsorted_intake_does_not_match_source_key_without_etag(
    tmp_path: Path,
) -> None:
    """A legacy source-key-only report must not suppress a reused source key."""

    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {"status": "copied", "source_key": M3M_JPG_KEY},
                ]
            }
        ),
        encoding="utf-8",
    )

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(processed_copy_report_path=str(copy_report)),
        object_lister=object_lister([s3_object(M3M_JPG_KEY, size=20, etag="new-etag")]),
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [M3M_SET]


def test_unsorted_intake_keeps_reuploaded_source_with_new_etag(
    tmp_path: Path,
) -> None:
    """ETag-aware copy reports should not hide a new object at a reused source key."""

    copy_report = tmp_path / "sorting-copy-report.json"
    copy_report.write_text(
        json.dumps(
            {
                "operations": [
                    {
                        "status": "copied",
                        "source_key": M3M_JPG_KEY,
                        "source_etag": "old-etag",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(processed_copy_report_path=str(copy_report)),
        object_lister=object_lister([s3_object(M3M_JPG_KEY, size=20, etag="new-etag")]),
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [M3M_SET]
    assert report["summary"]["object_count"] == 1


def test_unsorted_intake_max_sets_limits_returned_sets() -> None:
    """Bounded dry runs can inspect only the first grouped upload sets."""

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(max_sets=1),
        object_lister=object_lister(
            [
                s3_object(
                    I360_KEY,
                    size=40,
                    modified="2026-02-28T02:27:55+00:00",
                ),
                s3_object(M3M_JPG_KEY, size=20, etag="etag-2"),
            ]
        ),
    )

    assert report["summary"]["object_count"] == 2
    assert report["summary"]["set_count"] == 1
    assert [item["relative_set_path"] for item in report["sets"]] == [
        "I360/DCIM/Camera01/20260107_120100_022"
    ]
    assert len(report["review_queue"]) == 1


def test_manual_no_gps_backlog_stays_out_of_automatic_intake() -> None:
    """Manual backlog objects must not create extraction jobs or review rows."""
    objects = [
        s3_object("IHV_UPLOAD/_unsorted/NO_GPS/2026-08-06/a7cr/set/image.ARW", size=20),
        s3_object(I360_KEY, size=40),
    ]
    report = build_unsorted_media_intake_report(
        object_lister=object_lister(objects),
    )
    paths = discover_unsorted_media_intake_sets(object_lister=object_lister(objects))
    assert report["summary"]["object_count"] == 1
    assert paths == ["I360/DCIM/Camera01/20260107_120100_022"]


def test_m3m_misc_support_tree_stays_out_of_automatic_intake() -> None:
    """Exclude the entire support tree without excluding similarly named captures."""
    objects = [
        s3_object("IHV_UPLOAD/_unsorted/M3M/MISC/camera.db", size=10),
        s3_object("IHV_UPLOAD/_unsorted/M3M/MISC/THM/set/image.JPG", size=20),
        s3_object("IHV_UPLOAD/_unsorted/M3M/MISC_capture/image.JPG", size=30),
    ]
    report = build_unsorted_media_intake_report(object_lister=object_lister(objects))
    paths = discover_unsorted_media_intake_sets(object_lister=object_lister(objects))
    assert report["summary"]["object_count"] == 1
    assert paths == ["M3M/MISC_capture"]


def test_i360_misc_support_tree_stays_out_of_automatic_intake() -> None:
    """Keep support files out of discovery and reports while preserving captures."""
    objects = [
        s3_object("IHV_UPLOAD/_unsorted/I360/9 Jun data/MISC/RECRST_IDX3.SUCC", size=10),
        s3_object("IHV_UPLOAD/_unsorted/I360/9 Jun data/MISC/Camera01/clip.insv.pb", size=20),
        s3_object("IHV_UPLOAD/_unsorted/I360/9 Jun data/MISC_capture/image.JPG", size=30),
        s3_object(I360_KEY, size=40),
    ]
    report = build_unsorted_media_intake_report(object_lister=object_lister(objects))
    paths = discover_unsorted_media_intake_sets(object_lister=object_lister(objects))
    assert report["summary"]["object_count"] == 2
    assert paths == [
        "I360/9 Jun data/MISC_capture",
        "I360/DCIM/Camera01/20260107_120100_022",
    ]
