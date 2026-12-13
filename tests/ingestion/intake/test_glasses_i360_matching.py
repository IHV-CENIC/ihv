"""Exercise glasses location inference through the complete intake path."""

import json
from datetime import datetime
from pathlib import Path

import pytest
from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.gps.gps_exiftool_parsing import parse_insta360_timed_gps_text
from ingestion.intake.unsorted_intake import build_unsorted_media_intake_report
from ingestion.intake.unsorted_intake_options import UnsortedIntakeOptions
from tests.support.block_polygon_test_support import h4_block_polygons
from tests.support.map_ingestion_unsorted_report_support import object_lister, s3_object


@pytest.mark.parametrize("use_reference", [False, True])
@pytest.mark.parametrize("container_capture", [None, "2026-07-26T22:37:54"])
@pytest.mark.parametrize(
    ("capture", "samples", "matched"),
    [
        (
            "2026-07-24T12:35:10-07:00",
            [("19:35:00", [-122.4, 38.5]), ("19:35:20", [-122.4, 38.5001])],
            True,
        ),
        (
            "2026-07-24T12:35:00-07:00",
            [("19:35:00", [-122.4, 38.5]), ("19:35:00", [-122.4, 38.5001])],
            False,
        ),
        (
            "2026-07-24T12:35:13-07:00",
            [("19:35:00", [-122.4, 38.5]), ("19:35:20", [-122.4, 38.5])],
            True,
        ),
        (
            "2026-07-24T12:34:59-07:00",
            [("19:35:00", [-122.4, 38.5]), ("19:35:20", [-122.4, 38.5])],
            False,
        ),
        (
            "2026-07-24T12:35:13-07:00",
            [("19:30:00", [-122.4, 38.5]), ("19:40:00", [-122.4, 38.5])],
            False,
        ),
        (
            "2026-07-25T12:35:13-07:00",
            [("19:35:00", [-122.4, 38.5]), ("19:35:20", [-122.4, 38.5])],
            False,
        ),
    ],
)
def test_intake_matches_only_overlapping_close_i360_samples(
    capture, samples, matched, use_reference, container_capture, tmp_path
):
    """Inferred GPS drives block assignment and keeps exact I360 provenance."""
    stem = "IHV_UPLOAD/_unsorted/glasses/od_photo-1142"
    i360 = "IHV_UPLOAD/_unsorted/I360/VID_20260724_123500_00_001.insv"
    content = f'<x xmlns:p="http://ns.adobe.com/photoshop/1.0/" p:DateCreated="{capture}"/>'
    reference = tmp_path / "reference.json"
    reference.write_text(
        json.dumps(
            {
                "files": [
                    {
                        "key": i360,
                        "etag": "etag-1",
                        "size": 1000,
                        "embedded_gps_metadata": {
                            "gps_samples": [
                                {"timestamp": f"2026-07-24T{time}+00:00", "point": point}
                                for time, point in samples
                            ]
                        },
                    }
                ]
            }
        )
    )
    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            parse_sidecar_content=True,
            parse_embedded_gps_content=True,
            i360_reference_report_path=str(reference) if use_reference else None,
        ),
        object_lister=object_lister(
            [
                s3_object(stem + (".mov" if container_capture else ".heic"), size=200),
                s3_object(stem + ".xmp", size=100),
                s3_object(i360, size=1000),
            ]
        ),
        readers=MediaInspectionReaders(
            sidecar_loader=lambda *_: content,
            embedded_gps_loader=lambda _b, key, _e, _m: {
                "capture_datetime": container_capture if key != i360 else None,
                "duration_seconds": 120.0 if key != i360 else None,
                "points": [point for _, point in samples]
                if key == i360 and not use_reference
                else [],
                "gps_samples": [
                    {"timestamp": f"2026-07-24T{time}+00:00", "point": point}
                    for time, point in samples
                ]
                if key == i360 and not use_reference
                else [],
            },
        ),
        block_polygons=h4_block_polygons(),
    )
    record = next(s for s in report["sets"] if s["sorting_candidate"]["source"] == "glasses")
    assert (record["sorting_candidate"]["status"] == "ready") == matched
    assert ("no_gps" not in record["set_flags"]) == matched
    if matched:
        assert record["sorting_candidate"]["block_id"] == "H4"
        assert record["extracted_metadata"]["capture_date"] == "2026-07-24"
        assert (
            record["extracted_metadata"]["capture_geometry"]["geometry_source"]
            == "i360_timestamp_match"
        )
        file = next(f for f in record["files"] if f["role"] == "media")
        assert file["embedded_gps_metadata"]["point_count"] == 0
        evidence = file["inferred_gps_metadata"]["provenance"]
        assert evidence["source_key"] == i360
        assert evidence["delta_seconds"] == min(
            abs(
                (
                    datetime.fromisoformat(f"2026-07-24T{time}+00:00")
                    - datetime.fromisoformat(capture)
                ).total_seconds()
            )
            for time, _ in samples
        )
        assert evidence["point"] == [-122.4, 38.5]


def test_timed_i360_parser_keeps_pairs_and_rejects_incomplete_samples():
    """Missing fields must not borrow coordinates from adjacent GPS records."""
    text = """GPS Date/Time : 2026:07:24 19:35:00Z
GPS Latitude : 38.5
GPS Longitude : -122.4
GPS Date/Time : invalid
GPS Latitude : 39.0
GPS Longitude : -123.0
GPS Date/Time : 2026:07:24 19:35:02Z
GPS Latitude : 38.6
GPS Date/Time : 2026:07:24 19:35:03Z
GPS Longitude : -122.5
GPS Date/Time : 2026:07:24 19:35:04Z
GPS Latitude : 38.7
GPS Longitude : -122.6"""
    samples = parse_insta360_timed_gps_text(text, sample_every=1, max_points=2)
    assert samples == [
        {"timestamp": "2026-07-24T19:35:00+00:00", "point": [-122.4, 38.5]},
        {"timestamp": "2026-07-24T19:35:04+00:00", "point": [-122.6, 38.7]},
    ]


def test_real_i360_dump_preserves_utc_sample_endpoints():
    """The parser reads a real I360 dump into UTC samples with exact first and last times."""
    path = Path(
        "gis/field_capture/metadata_dumps/VID_20260107_120100_00_023.exiftool.embedded.txt"
    )
    samples = parse_insta360_timed_gps_text(path.read_text(), sample_every=1, max_points=500)
    assert len(samples) == 500
    assert samples[0]["timestamp"] == "2026-01-07T21:01:01.400000+00:00"
    assert samples[-1]["timestamp"] == "2026-01-07T21:18:40.200000+00:00"


def test_parallel_merge_matches_across_partial_reports():
    """The merge sees I360 evidence that the glasses extraction pod cannot see."""
    from ingestion.intake.unsorted_intake import merge_unsorted_media_intake_reports

    stem = "IHV_UPLOAD/_unsorted/glasses/photo"
    i360 = "IHV_UPLOAD/_unsorted/I360/VID_20260724_123500_00_001.insv"
    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(parse_sidecar_content=True),
        object_lister=object_lister(
            [
                s3_object(stem + ".heic", size=200),
                s3_object(stem + ".xmp", size=100),
                s3_object(i360, size=1000),
            ]
        ),
        readers=MediaInspectionReaders(
            sidecar_loader=lambda *_: (
                '<x xmlns:p="http://ns.adobe.com/photoshop/1.0/" '
                'p:DateCreated="2026-07-24T12:35:13-07:00"/>'
            )
        ),
    )
    for record in report["sets"]:
        for file in record["files"]:
            if file["key"] == i360:
                file["embedded_gps_metadata"] = {
                    "gps_samples": [
                        {"timestamp": "2026-07-24T19:35:00Z", "point": [-122.4, 38.5]},
                        {"timestamp": "2026-07-24T19:35:20Z", "point": [-122.4, 38.5]},
                    ]
                }
    merged = merge_unsorted_media_intake_reports([{"sets": [s]} for s in report["sets"]])
    glasses = next(s for s in merged["sets"] if s["sorting_candidate"]["source"] == "glasses")
    assert glasses["extracted_metadata"]["inferred_gps_summary"]["point_count"] == 1
    assert "no_gps" not in glasses["set_flags"]
    assert "inferred_gps_summary" not in report["sets"][-1]["extracted_metadata"]


@pytest.mark.parametrize(
    ("i360_point", "conflict"),
    [([-122.4, 38.508], True), ([-122.4, 38.5005], False)],
)
def test_native_gps_far_from_the_matched_i360_sample_needs_review(
    i360_point, conflict, tmp_path
):
    """Native GPS stays, but a distant time-matched I360 sample sends the set to review."""
    stem = "IHV_UPLOAD/_unsorted/glasses/20260723_092658_2184047b"
    i360 = "IHV/SORTED/BLOCKS/H4/2026-07-23/i360/VID_20260723_092316_00_001.insv"
    reference = tmp_path / "reference.json"
    reference.write_text(
        json.dumps(
            {
                "files": [
                    {
                        "key": i360,
                        "etag": "etag-1",
                        "size": 1000,
                        "embedded_gps_metadata": {
                            "gps_samples": [
                                {
                                    "timestamp": "2026-07-23T16:26:58+00:00",
                                    "point": i360_point,
                                },
                                {
                                    "timestamp": "2026-07-23T16:27:20+00:00",
                                    "point": i360_point,
                                },
                            ]
                        },
                    }
                ]
            }
        )
    )
    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            parse_embedded_gps_content=True,
            i360_reference_report_path=str(reference),
        ),
        object_lister=object_lister([s3_object(stem + ".jpg", size=200)]),
        readers=MediaInspectionReaders(
            embedded_gps_loader=lambda *_: {
                "capture_datetime": "2026-07-23T09:26:58-07:00",
                "points": [[-122.4, 38.5]],
            },
        ),
        block_polygons=h4_block_polygons(),
    )
    record = report["sets"][0]
    file = next(f for f in record["files"] if f["role"] == "media")
    assert file["embedded_gps_metadata"]["point_count"] == 1
    assert "inferred_gps_metadata" not in file
    assert record["sorting_candidate"]["block_id"] == "H4"
    assert (record["sorting_candidate"]["status"] == "needs_review") == conflict
    reasons = [r for r in record["sorting_candidate"]["reasons"] if "I360" in r]
    if conflict:
        evidence = file["i360_gps_conflict"]
        assert evidence["source_key"] == i360
        assert evidence["native_point"] == [-122.4, 38.5]
        assert evidence["point"] == i360_point
        assert evidence["distance_meters"] == pytest.approx(890, abs=5)
        assert evidence["max_distance_meters"] == 150.0
        assert reasons == [
            "native GPS of 20260723_092658_2184047b.jpg is 890 m from the time-matched "
            "I360 sample"
        ]
    else:
        assert "i360_gps_conflict" not in file
        assert reasons == []


def test_merge_flags_a_native_gps_conflict_once():
    """A repeated merge keeps one conflict reason for the I360 sample it found."""
    from ingestion.intake.unsorted_intake import merge_unsorted_media_intake_reports

    stem = "IHV_UPLOAD/_unsorted/glasses/photo"
    i360 = "IHV_UPLOAD/_unsorted/I360/VID_20260723_092316_00_001.insv"
    samples = [
        {"timestamp": "2026-07-23T16:26:58+00:00", "point": [-122.4, 38.508]},
        {"timestamp": "2026-07-23T16:27:20+00:00", "point": [-122.4, 38.508]},
    ]
    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(parse_embedded_gps_content=True),
        object_lister=object_lister(
            [s3_object(stem + ".jpg", size=200), s3_object(i360, size=1000)]
        ),
        readers=MediaInspectionReaders(
            embedded_gps_loader=lambda _b, key, _e, _m: (
                {"gps_samples": samples}
                if key == i360
                else {
                    "capture_datetime": "2026-07-23T09:26:58-07:00",
                    "points": [[-122.4, 38.5]],
                }
            ),
        ),
        block_polygons=h4_block_polygons(),
    )
    merged = merge_unsorted_media_intake_reports([{"sets": [s]} for s in report["sets"]])
    again = merge_unsorted_media_intake_reports([merged])
    for result in (merged, again):
        glasses = next(
            s for s in result["sets"] if s["sorting_candidate"]["source"] == "glasses"
        )
        assert glasses["sorting_candidate"]["status"] == "needs_review"
        assert [r for r in glasses["sorting_candidate"]["reasons"] if "I360" in r] == [
            "native GPS of photo.jpg is 890 m from the time-matched I360 sample"
        ]
