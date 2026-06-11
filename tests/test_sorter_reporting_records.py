"""Regression tests for sorter waypoint and position record helpers."""

from __future__ import annotations

from pathlib import Path

from ihv_sorter import set_reports
from ihv_sorter.set_report_records import GPS_ASSIGNMENT_REPORT_VERSION

from sorter_reporting_support import (
    build_media_set,
    m3m_assignment_with_gps,
    minimal_date_info,
    minimal_m3m_assignment,
)


def test_is_in_m3m_waypoint1_zone_true_for_point_inside() -> None:
    """Treat points inside the waypoint-1 polygon as in-zone."""
    assert set_reports.is_in_m3m_waypoint1_zone(-122.899, 38.455) is True


def test_is_in_m3m_waypoint1_zone_false_for_point_outside() -> None:
    """Reject points that are far outside the waypoint-1 polygon."""
    assert set_reports.is_in_m3m_waypoint1_zone(-122.7, 38.5) is False


def test_build_set_report_record_waypoint1_true_for_m3m_point_in_zone(
    tmp_path: Path,
) -> None:
    """Mark waypoint 1 as present and in-zone for M3M sets with a matching point."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [minimal_m3m_assignment()],
        minimal_date_info(),
        waypoint_1_point=(-122.899, 38.455),
    )

    assert record["waypoint_1"] == {"has_gps": True, "in_zone": True}


def test_build_set_report_record_waypoint1_false_for_m3m_point_outside_zone(
    tmp_path: Path,
) -> None:
    """Mark waypoint 1 as present but out of zone when the point misses the polygon."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [minimal_m3m_assignment()],
        minimal_date_info(),
        waypoint_1_point=(-122.7, 38.5),
    )

    assert record["waypoint_1"] == {"has_gps": True, "in_zone": False}


def test_build_set_report_record_waypoint1_no_gps_when_point_is_none(
    tmp_path: Path,
) -> None:
    """Mark waypoint 1 as lacking GPS when no point is provided."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [minimal_m3m_assignment()],
        minimal_date_info(),
        waypoint_1_point=None,
    )

    assert record["waypoint_1"] == {"has_gps": False, "in_zone": None}


def test_build_set_report_record_no_waypoint1_for_non_m3m_set(
    tmp_path: Path,
) -> None:
    """Omit the waypoint-1 block entirely for non-M3M sources."""
    media_set = build_media_set(
        tmp_path,
        source="mini",
        file_names=["DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [minimal_m3m_assignment()],
        minimal_date_info(),
        waypoint_1_point=(-122.899, 38.455),
    )

    assert "waypoint_1" not in record


def test_build_set_report_record_waypoint1_present_when_source_is_uppercase_m3m(
    tmp_path: Path,
) -> None:
    """Treat uppercase `M3M` sources the same as lowercase `m3m` for waypoint logic."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [minimal_m3m_assignment()],
        minimal_date_info(),
        waypoint_1_point=(-122.899, 38.455),
    )

    assert "waypoint_1" in record


def test_build_set_position_records_start_and_end_with_gps() -> None:
    """Pick the first and last GPS-tagged assignments as start and end positions."""
    assignments = [
        m3m_assignment_with_gps("DJI_0001.JPG", -122.900, 38.454, "F"),
        m3m_assignment_with_gps("DJI_0002.JPG", -122.901, 38.455, "G"),
        m3m_assignment_with_gps("DJI_0003.JPG", -122.902, 38.456, "H"),
    ]

    start, end = set_reports.build_set_position_records(assignments)

    assert start == {
        "file": "DJI_0001.JPG",
        "lon": -122.900,
        "lat": 38.454,
        "block": "F",
    }
    assert end == {
        "file": "DJI_0003.JPG",
        "lon": -122.902,
        "lat": 38.456,
        "block": "H",
    }


def test_build_set_position_records_skips_first_for_start_when_flag_set() -> None:
    """Skip the first GPS point when waypoint-1 logic reserves it for a launch marker."""
    assignments = [
        m3m_assignment_with_gps("DJI_0001.JPG", -122.899, 38.455, "WP"),
        m3m_assignment_with_gps("DJI_0002.JPG", -122.900, 38.454, "F"),
        m3m_assignment_with_gps("DJI_0003.JPG", -122.902, 38.456, "H"),
    ]

    start, end = set_reports.build_set_position_records(
        assignments,
        skip_first_for_start=True,
    )

    assert start is not None
    assert start["file"] == "DJI_0002.JPG"
    assert start["block"] == "F"
    assert end is not None
    assert end["file"] == "DJI_0003.JPG"


def test_build_set_position_records_returns_none_when_no_gps() -> None:
    """Return no start or end positions when every assignment lacks GPS data."""
    assignments = [minimal_m3m_assignment(), minimal_m3m_assignment()]

    start, end = set_reports.build_set_position_records(assignments)

    assert start is None
    assert end is None


def test_build_set_position_records_uses_only_entry_when_skip_and_single() -> None:
    """With skip_first_for_start=True but only one GPS entry, still use it."""
    assignments = [m3m_assignment_with_gps("DJI_0001.JPG", -122.900, 38.454, "F")]

    start, end = set_reports.build_set_position_records(
        assignments,
        skip_first_for_start=True,
    )

    assert start is not None
    assert start["file"] == "DJI_0001.JPG"
    assert end is not None
    assert end["file"] == "DJI_0001.JPG"


def test_build_set_report_record_includes_start_and_end_position(
    tmp_path: Path,
) -> None:
    """Store start and end position payloads on the set record when GPS is present."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.JPG", "DJI_0050.JPG"],
    )
    assignments = [
        m3m_assignment_with_gps("DJI_0001.JPG", -122.900, 38.454, "F"),
        m3m_assignment_with_gps("DJI_0050.JPG", -122.902, 38.456, "H"),
    ]

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        assignments,
        minimal_date_info(),
    )

    assert record["start_position"] == {
        "file": "DJI_0001.JPG",
        "lon": -122.900,
        "lat": 38.454,
        "block": "F",
    }
    assert record["end_position"] == {
        "file": "DJI_0050.JPG",
        "lon": -122.902,
        "lat": 38.456,
        "block": "H",
    }


def test_build_set_report_record_skips_first_for_start_when_waypoint1_in_zone(
    tmp_path: Path,
) -> None:
    """Skip the launch waypoint when deriving the report's start position."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.JPG", "DJI_0002.JPG"],
    )
    assignments = [
        m3m_assignment_with_gps("DJI_0001.JPG", -122.899, 38.455, "WP"),
        m3m_assignment_with_gps("DJI_0002.JPG", -122.900, 38.454, "F"),
    ]

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        assignments,
        minimal_date_info(),
        waypoint_1_point=(-122.899, 38.455),
    )

    assert record["start_position"]["file"] == "DJI_0002.JPG"
    assert record["end_position"]["file"] == "DJI_0002.JPG"


def test_build_set_report_record_no_positions_when_no_gps(
    tmp_path: Path,
) -> None:
    """Omit position payloads entirely when the assignments have no GPS points."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [minimal_m3m_assignment()],
        minimal_date_info(),
    )

    assert "start_position" not in record
    assert "end_position" not in record


def test_build_set_report_record_tags_outside_polygon_gps_with_nearest_block(
    tmp_path: Path,
) -> None:
    """Outside-polygon GPS should be tagged with nearest block and distance."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.MP4"],
        mode="i360-video-set",
    )
    assignment = minimal_m3m_assignment()
    assignment.point_count = 11
    assignment.point_blocks = ["UNKNOWN"] * 11
    assignment.nearest_block = "I"
    assignment.nearest_block_dist_m = 4.2

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [assignment],
        minimal_date_info(),
    )

    assert record["assigned_blocks"] == "I (4m) (11/11, 100%)"
    assert record["primary_block"] == "UNKNOWN"
    assert record["routing_note"] == "GPS points found outside block polygons"
    assert record["destination"] == "IHV_BLOCKS/UNKNOWN/2026-04-25/M3M/DJI_0001.MP4"
    assert record["nearest_unknown_block"] == {"block": "I", "dist_m": 4}
    assert record["filename_chunks"][0]["block"] == "UNKNOWN"
    assert record["filename_chunks"][0]["block_display"] == "I (4m)"
    assert record["video_point_chunks"] == [
        {
            "start": 1,
            "end": 11,
            "block": "UNKNOWN",
            "count": 11,
            "nearest_block": "I",
            "nearest_block_dist_m": 4,
            "block_display": "I (4m)",
        }
    ]


def test_build_set_report_record_keeps_true_no_gps_separate(
    tmp_path: Path,
) -> None:
    """UNKNOWN assignments without point evidence still render as no GPS."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.MP4"],
        mode="i360-video-set",
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [minimal_m3m_assignment()],
        minimal_date_info(),
    )

    assert record["assigned_blocks"] == "UNKNOWN"
    assert record["routing_note"] == "No GPS hits found"
    assert record["nearest_unknown_block"] is None


def test_build_set_report_record_includes_gps_warnings_and_version(
    tmp_path: Path,
) -> None:
    """Structured set records carry GPS quality warnings and assignment version."""
    media_set = build_media_set(
        tmp_path,
        source="M3M",
        file_names=["DJI_0001.MP4"],
        mode="i360-video-set",
    )
    assignment = minimal_m3m_assignment()
    assignment.gps_warnings.append("GPS sidecar has repeated stationary coordinates")

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [assignment],
        minimal_date_info(),
    )

    assert record["gps_assignment_version"] == GPS_ASSIGNMENT_REPORT_VERSION
    assert record["gps_warnings"] == ["GPS sidecar has repeated stationary coordinates"]
