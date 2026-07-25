"""Tests for embedded GPS behavior in unsorted-intake reports."""

from __future__ import annotations

from map.ingestion.altitude_samples import AltitudeSample
from map.ingestion.unsorted_intake import (
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
)
from map.ingestion.sorting_approval import build_sorting_approval_plan
from tests.map_ingestion_unsorted_report_support import (
    I360_KEY,
    I360_LRV_KEY,
    M3M_JPG_KEY,
    M3M_SET,
    M3M_SRT_KEY,
    MINI_JPG_KEY,
    UNSORTED_PREFIX,
    h4_block_polygons,
    object_lister,
    s3_object,
)


def test_unsorted_intake_assigns_block_from_embedded_media_gps() -> None:
    """Embedded media GPS can feed the same block-assignment path as sidecars."""

    seen_embedded_keys: list[str] = []

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        """Return one embedded GPS point inside the fixture H4 polygon."""
        seen_embedded_keys.append(key)
        assert max_points == 12
        return {"points": [(-122.4001, 38.5001)], "altitude_samples": [AltitudeSample(34.25)]}

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=1,
            embedded_gps_max_points=12,
        ),
        object_lister=object_lister([s3_object(MINI_JPG_KEY, size=20)]),
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    assert seen_embedded_keys == [MINI_JPG_KEY]
    assert report["summary"]["by_sorting_status"] == {"ready": 1}
    assert report["summary"]["review_queue"]["review_item_count"] == 0
    media_set = report["sets"][0]
    assert media_set["relative_set_path"] == "Mini/DCIM/DJI_001/DJI_20260325150238_0001"
    assert media_set["sorting_candidate"]["status"] == "ready"
    assert media_set["sorting_candidate"]["block_id"] == "H4"
    assert media_set["extracted_metadata"]["embedded_gps_summary"] == {
        "altitude_count": 1,
        "average_altitude_m": 34.25,
        "first_point": [-122.4001, 38.5001],
        "first_altitude_m": 34.25,
        "last_point": [-122.4001, 38.5001],
        "last_altitude_m": 34.25,
        "max_altitude_m": 34.25,
        "media_file_count": 1,
        "min_altitude_m": 34.25,
        "parsed_media_file_count": 1,
        "point_count": 1,
    }
    assert media_set["extracted_metadata"]["altitude_summary"] == {
        "altitude_count": 1,
        "altitude_source": "embedded_gps",
        "average_altitude_m": 34.25,
        "first_altitude_m": 34.25,
        "last_altitude_m": 34.25,
        "max_altitude_m": 34.25,
        "min_altitude_m": 34.25,
    }
    assert media_set["extracted_metadata"]["capture_geometry"] == {
        "bbox": [-122.4001, 38.5001, -122.4001, 38.5001],
        "geometry_source": "embedded_gps",
        "point": {"coordinates": [-122.4001, 38.5001], "type": "Point"},
        "point_count": 1,
        "sources": ["embedded_gps"],
    }
    assert media_set["extracted_metadata"]["spatial_record_candidates"] == [
        {
            "assignment_confidence": "high",
            "assignment_method": "gps_polygon_intersection",
            "block_id": "H4",
            "dataset_id": "mini-2026-03-25-dji-20260325150238-0001",
            "geometry": {"coordinates": [-122.4001, 38.5001], "type": "Point"},
            "geometry_source": "embedded_gps",
            "geometry_type": "point",
            "point_count": 1,
            "spatial_asset_id": ("mini-2026-03-25-dji-20260325150238-0001-gps-point"),
            "suggested_block_id": "H4",
        }
    ]


def test_unsorted_intake_embedded_gps_only_runs_when_sidecars_have_no_points() -> None:
    """Review extraction should not download media when sidecar GPS already exists."""

    seen_embedded_keys: list[str] = []

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        """Return a GPS-bearing M3M sidecar."""
        return "[latitude: 38.5001] [longitude: -122.4001]\n"

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        """Return I360 embedded GPS and record which object was localized."""
        seen_embedded_keys.append(key)
        return {"points": [(-122.4002, 38.5002)]}

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            parse_sidecar_content=True,
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=1,
        ),
        object_lister=object_lister(
            [
                s3_object(M3M_JPG_KEY, size=20),
                s3_object(M3M_SRT_KEY, size=10),
                s3_object(I360_KEY, size=40),
                s3_object(I360_LRV_KEY, size=15),
            ]
        ),
        sidecar_loader=fake_sidecar_loader,
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    assert seen_embedded_keys == [I360_KEY]
    sets = {item["relative_set_path"]: item for item in report["sets"]}
    m3m = sets[M3M_SET]
    i360 = sets["I360/DCIM/Camera01/20260107_120100_022"]
    assert m3m["extracted_metadata"]["sidecar_gps_summary"]["point_count"] == 1
    assert m3m["extracted_metadata"]["embedded_gps_summary"] == {
        "first_point": None,
        "last_point": None,
        "media_file_count": 1,
        "parsed_media_file_count": 0,
        "point_count": 0,
    }
    m3m_media = next(item for item in m3m["files"] if item["role"] == "media")
    assert m3m_media["embedded_gps_metadata"]["reason"] == (
        "skipped embedded GPS extraction because sidecar GPS points were parsed"
    )
    assert i360["extracted_metadata"]["sidecar_gps_summary"]["point_count"] == 0
    assert i360["extracted_metadata"]["embedded_gps_summary"]["point_count"] == 1
    assert i360["extracted_metadata"]["i360_embedded_metadata"] == {
        "source_csv": "metadata/I360_EMBEDDED.csv",
        "matched_category": "GPS telemetry",
        "match_reason": "embedded GPS points parsed from I360 media",
        "point_count": 1,
        "record_count": 7,
        "records": [
            {
                "field_name": "GPS Altitude",
                "category": "GPS telemetry",
                "scope": "per-frame",
                "primary_group": "Insta360",
            },
            {
                "field_name": "GPS Date/Time",
                "category": "GPS telemetry",
                "scope": "per-frame",
                "primary_group": "Insta360",
            },
            {
                "field_name": "GPS Latitude",
                "category": "GPS telemetry",
                "scope": "per-frame",
                "primary_group": "Insta360",
            },
            {
                "field_name": "GPS Longitude",
                "category": "GPS telemetry",
                "scope": "per-frame",
                "primary_group": "Insta360",
            },
            {
                "field_name": "GPS Position",
                "category": "GPS telemetry",
                "scope": "header",
                "primary_group": "Composite",
            },
            {
                "field_name": "GPS Speed",
                "category": "GPS telemetry",
                "scope": "per-frame",
                "primary_group": "Insta360",
            },
            {
                "field_name": "GPS Track",
                "category": "GPS telemetry",
                "scope": "per-frame",
                "primary_group": "Insta360",
            },
        ],
    }
    assert i360["sorting_candidate"]["block_id"] == "H4"
    i360_files = {item["file_name"]: item for item in i360["files"]}
    assert i360_files["LRV_20260107_120100_01_022.lrv"]["sidecar_for_key"] == I360_KEY
    assert i360_files["VID_20260107_120100_00_022.insv"]["sidecar_keys"] == [I360_LRV_KEY]


def test_unsorted_intake_limits_embedded_gps_sets() -> None:
    """Embedded extraction can be capped independently of the number of review sets."""

    seen_embedded_keys: list[str] = []

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        seen_embedded_keys.append(key)
        return {"points": [(-122.4001, 38.5001)]}

    second_i360_key = f"{UNSORTED_PREFIX}/I360/DCIM/Camera01/VID_20260107_120200_00_023.insv"
    second_i360_lrv_key = (
        f"{UNSORTED_PREFIX}/I360/DCIM/Camera01/LRV_20260107_120200_01_023.lrv"
    )
    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=1,
            max_embedded_gps_sets=1,
        ),
        object_lister=object_lister(
            [
                s3_object(I360_KEY, size=40),
                s3_object(I360_LRV_KEY, size=15),
                s3_object(second_i360_key, size=40),
                s3_object(second_i360_lrv_key, size=15),
            ]
        ),
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    assert seen_embedded_keys == [I360_KEY]
    embedded_counts = [
        item["extracted_metadata"]["embedded_gps_summary"]["point_count"]
        for item in report["sets"]
    ]
    assert embedded_counts == [1, 0]


def test_unsorted_intake_groups_adjacent_same_block_i360_videos_for_actions() -> None:
    """Adjacent same-block I360 videos become one ready move/action set."""

    second_i360_key = f"{UNSORTED_PREFIX}/I360/DCIM/Camera01/VID_20260107_120200_00_023.insv"
    second_i360_lrv_key = (
        f"{UNSORTED_PREFIX}/I360/DCIM/Camera01/LRV_20260107_120200_01_023.lrv"
    )

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        if key == I360_KEY:
            return {"points": [(-122.4001, 38.5001), (-122.4002, 38.5002)]}
        return {"points": [(-122.4090, 38.5090), (-122.4089, 38.5089)]}

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=1,
        ),
        object_lister=object_lister(
            [
                s3_object(I360_KEY, size=40),
                s3_object(I360_LRV_KEY, size=15),
                s3_object(second_i360_key, size=40),
                s3_object(second_i360_lrv_key, size=15),
            ]
        ),
        embedded_gps_loader=fake_embedded_gps_loader,
        block_polygons=h4_block_polygons(),
    )

    assert report["summary"]["set_count"] == 1
    media_set = report["sets"][0]
    assert media_set["relative_set_path"] == (
        "I360/DCIM/Camera01/20260107_120100_022--20260107_120200_023"
    )
    assert media_set["object_count"] == 4
    assert media_set["sorting_candidate"]["status"] == "ready"
    assert media_set["sorting_candidate"]["block_id"] == "H4"
    assert media_set["sorting_candidate"]["destination_prefix"] == (
        "IHV/SORTED/BLOCKS/H4/2026-01-07/i360/20260107_120100_022--20260107_120200_023/"
    )

    action_group = media_set["extracted_metadata"]["i360_action_group"]
    assert action_group["action"] == "group_i360_videos"
    assert action_group["grouped_for"] == "moves_and_actions"
    assert len(action_group["segments"]) == 2
    assert action_group["member_relative_set_paths"] == [
        "I360/DCIM/Camera01/20260107_120100_022",
        "I360/DCIM/Camera01/20260107_120200_023",
    ]
    assert [
        segment["spatial_assignment"]["block_id"] for segment in action_group["segments"]
    ] == ["H4", "H4"]
    assert [
        segment["spatial_assignment"]["assignment_method"]
        for segment in action_group["segments"]
    ] == [
        "gps_polygon_intersection",
        "gps_polygon_intersection",
    ]
    approval = build_sorting_approval_plan(
        report,
        approved_set_ids=[media_set["set_id"]],
        generated_at="2026-01-07T12:30:00+00:00",
    )
    assert approval["summary"] == {
        "ready_candidate_count": 1,
        "approved_candidate_count": 1,
        "pending_candidate_count": 0,
        "skipped_set_count": 0,
        "approved_object_count": 4,
    }
    assert {
        item["source_key"] for item in approval["approval_candidates"][0]["copy_operations"]
    } == {I360_KEY, I360_LRV_KEY, second_i360_key, second_i360_lrv_key}


def test_unsorted_intake_skips_embedded_gps_when_media_exceeds_size_cap() -> None:
    """Large media files are recorded as skipped instead of being downloaded."""

    seen_embedded_keys: list[str] = []

    def fake_embedded_gps_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, object]:
        seen_embedded_keys.append(key)
        return {"points": [(-122.4001, 38.5001)]}

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            parse_embedded_gps_content=True,
            max_embedded_gps_files_per_set=1,
            max_embedded_gps_media_bytes=20,
        ),
        object_lister=object_lister(
            [
                s3_object(I360_KEY, size=40),
                s3_object(I360_LRV_KEY, size=15),
            ]
        ),
        embedded_gps_loader=fake_embedded_gps_loader,
    )

    assert seen_embedded_keys == []
    media_set = report["sets"][0]
    assert media_set["extracted_metadata"]["embedded_gps_summary"] == {
        "first_point": None,
        "last_point": None,
        "media_file_count": 1,
        "parsed_media_file_count": 0,
        "point_count": 0,
    }
    media_file = next(item for item in media_set["files"] if item["extension"] == ".insv")
    assert media_file["embedded_gps_metadata"]["reason"] == (
        "skipped embedded GPS extraction because media size exceeds "
        "max_embedded_gps_media_bytes"
    )
