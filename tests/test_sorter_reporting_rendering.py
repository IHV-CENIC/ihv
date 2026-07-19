"""Regression tests for sorter report line-rendering helpers."""

from __future__ import annotations

from scripts.ihv_sorter import (
    report_section_chunks,
    report_section_failed_set,
    report_section_gps_seam,
    report_section_positions,
    report_section_routing_detail,
    report_section_set_created,
    reporting,
)

from sorter_reporting_support import minimal_set_record


def test_reporting_exposes_only_report_builder() -> None:
    """Keep subsection modules private to the complete report renderer."""

    for name in (
        "report_section_chunks",
        "report_section_failed_set",
        "report_section_gps_seam",
        "report_section_positions",
        "report_section_routing_detail",
        "report_section_set_created",
    ):
        assert name not in reporting.__dict__
    assert set(reporting.__all__) == {"build_set_report_lines"}


def test_build_set_report_lines_includes_failed_set() -> None:
    """Render the expected plaintext lines for a failed set record."""
    record = {
        "set": "I360/DCIM/Camera01/VID_20251003_142015_00_014.insv",
        "status": "failed",
        "timestamp": "2026-04-22 08:39:17",
        "source": "I360",
        "mode": "i360-video-set",
        "error": "Failed to download s3://bucket/object after 3 attempts",
    }
    lines = report_section_failed_set.build_failed_set_report_lines(record)

    assert lines == [
        "Set: I360/DCIM/Camera01/VID_20251003_142015_00_014.insv",
        "Status: failed",
        "Timestamp: 2026-04-22 08:39:17",
        "Source: I360",
        "Mode: i360-video-set",
        "Error: Failed to download s3://bucket/object after 3 attempts",
    ]
    assert reporting.build_set_report_lines(record) == lines


def test_build_set_created_report_lines_includes_hint_details() -> None:
    """Render the full set-created subsection when every hint source is present."""
    lines = report_section_set_created.build_set_created_report_lines(
        minimal_set_record(
            set_created={
                "resolved_via": "metadata",
                "metadata_date": "2026-04-25",
                "metadata_source": "DateTimeOriginal",
                "metadata_file": "DJI_0001.JPG",
                "filename_date": "2026-04-24",
                "filename_file": "DJI_0001.JPG",
                "last_modified_date": "2026-04-26",
                "last_modified_source": "S3 LastModified",
                "last_modified_file": "DJI_0001.JPG",
                "discrepancy_note": "metadata differed from filename",
            }
        )
    )

    assert lines == [
        "Set created: 2026-04-25 | via metadata",
        "Set created metadata: 2026-04-25 | from DJI_0001.JPG | via DateTimeOriginal",
        "Set created filename hint: 2026-04-24 | from DJI_0001.JPG",
        "Set created last-modified hint: 2026-04-26 | from DJI_0001.JPG | via S3 LastModified",
        "Date discrepancy: metadata differed from filename",
    ]


def test_build_filename_chunk_report_lines_formats_destination_ranges() -> None:
    """Format filename-chunk ranges with the destination suffix."""
    lines = report_section_chunks.build_filename_chunk_report_lines(
        {
            "filename_chunks": [
                {
                    "start": "DJI_0001.JPG",
                    "end": "DJI_0003.JPG",
                    "block": "Ca",
                    "count": 3,
                    "destination": "IHV_BLOCKS/Ca/2026-04-25/M3M/DJI_001",
                }
            ]
        }
    )

    assert lines == [
        "Filename chunks:",
        (
            "  - DJI_0001.JPG .. DJI_0003.JPG -> Ca (3 files) | "
            "IHV_BLOCKS/Ca/2026-04-25/M3M/DJI_001"
        ),
    ]


def test_build_filename_chunk_report_lines_uses_nearest_block_display() -> None:
    """Render nearest-block tags for outside-polygon GPS chunks."""
    lines = report_section_chunks.build_filename_chunk_report_lines(
        {
            "filename_chunks": [
                {
                    "start": "DJI_0001.MP4",
                    "end": "DJI_0001.MP4",
                    "block": "UNKNOWN",
                    "block_display": "I (4m)",
                    "count": 1,
                    "destination": "IHV_BLOCKS/UNKNOWN/2026-04-25/M3M/DJI_0001.MP4",
                }
            ]
        }
    )

    assert lines == [
        "Filename chunks:",
        (
            "  - DJI_0001.MP4 -> I (4m) (1 file) | "
            "IHV_BLOCKS/UNKNOWN/2026-04-25/M3M/DJI_0001.MP4"
        ),
    ]


def test_build_video_point_chunk_report_lines_uses_nearest_block_display() -> None:
    """Render nearest-block tags for outside-polygon video GPS samples."""
    lines = report_section_chunks.build_video_point_chunk_report_lines(
        {
            "video_point_chunks": [
                {
                    "start": 1,
                    "end": 11,
                    "block": "UNKNOWN",
                    "block_display": "I (4m)",
                    "count": 11,
                }
            ]
        }
    )

    assert lines == [
        "Video point chunks:",
        "  - samples 1..11 -> I (4m) (11 samples)",
    ]


def test_build_gps_seam_report_line_includes_timestamp_and_distance() -> None:
    """Render the seam summary with both timestamp and GPS distance details."""
    line = report_section_gps_seam.build_gps_seam_report_line(
        {
            "gps_seam": {
                "detected": True,
                "seam_transition": {
                    "before_block": "Ca",
                    "after_block": "Cb",
                    "before_end": "DJI_0009.JPG",
                    "after_start": "DJI_0010.JPG",
                },
                "seam_analysis": {
                    "timestamp_seam_before": "2026-04-25T10:00:00",
                    "timestamp_seam_after": "2026-04-25T10:01:30",
                    "timestamp_gap_s": 90,
                    "gps_seam_before": "-122.9,38.45",
                    "gps_seam_after": "-122.8,38.46",
                    "gps_distance_m": 125,
                },
            }
        }
    )

    assert line == (
        "GPS seam detected: Ca -> Cb between DJI_0009.JPG and DJI_0010.JPG; "
        "timestamp seam 2026-04-25T10:00:00 -> 2026-04-25T10:01:30 (90s); "
        "GPS seam -122.9,38.45 -> -122.8,38.46 (125m)"
    )


def test_build_set_report_lines_waypoint1_true() -> None:
    """Render a positive waypoint-1 status when the record is in-zone."""
    record = minimal_set_record(waypoint_1={"has_gps": True, "in_zone": True})
    lines = report_section_routing_detail.build_routing_detail_report_lines(record)
    assert "Waypoint 1?: true" in lines


def test_build_set_report_lines_waypoint1_false_out_of_zone() -> None:
    """Render a negative waypoint-1 status without the no-GPS suffix when out of zone."""
    record = minimal_set_record(waypoint_1={"has_gps": True, "in_zone": False})
    lines = report_section_routing_detail.build_routing_detail_report_lines(record)
    assert "Waypoint 1?: false" in lines
    assert "Waypoint 1?: false (no GPS)" not in lines


def test_build_set_report_lines_waypoint1_false_no_gps() -> None:
    """Render the no-GPS waypoint-1 text when the record has no waypoint coordinates."""
    record = minimal_set_record(waypoint_1={"has_gps": False, "in_zone": None})
    lines = report_section_routing_detail.build_routing_detail_report_lines(record)
    assert "Waypoint 1?: false (no GPS)" in lines


def test_build_set_report_lines_no_waypoint1_when_field_absent() -> None:
    """Omit waypoint-1 text entirely when the field is absent from the record."""
    record = minimal_set_record()
    lines = report_section_routing_detail.build_routing_detail_report_lines(record)
    assert not any(line.startswith("Waypoint 1?:") for line in lines)


def test_build_set_report_lines_includes_gps_warnings() -> None:
    """Render suspect GPS evidence warnings near routing details."""
    record = minimal_set_record(
        routing_note="No trusted GPS hits found",
        gps_warnings=[
            "GPS sidecar DJI_20260325120628_0291_D_point40.SRT has 11397 rows "
            "but only 1 unique coordinate; recording may be stationary or GPS may be stuck"
        ],
    )

    lines = report_section_routing_detail.build_routing_detail_report_lines(record)

    assert (
        "GPS warning: GPS sidecar DJI_20260325120628_0291_D_point40.SRT has "
        "11397 rows but only 1 unique coordinate; recording may be stationary "
        "or GPS may be stuck"
    ) in lines


def test_build_set_report_lines_includes_start_position() -> None:
    """Render the start-position line when the record includes a start payload."""
    record = minimal_set_record(
        start_position={
            "file": "DJI_0001.JPG",
            "lon": -122.9,
            "lat": 38.454,
            "block": "F",
        }
    )
    lines = report_section_positions.build_set_position_report_lines(record)

    assert any(line.startswith("Start position:") for line in lines)
    start_line = next(line for line in lines if line.startswith("Start position:"))
    assert "-122.9" in start_line
    assert "38.454" in start_line
    assert "(F)" in start_line
    assert "DJI_0001.JPG" in start_line


def test_build_set_report_lines_includes_end_position() -> None:
    """Render the end-position line when the record includes an end payload."""
    record = minimal_set_record(
        end_position={
            "file": "DJI_0050.JPG",
            "lon": -122.901,
            "lat": 38.456,
            "block": "H",
        }
    )
    lines = report_section_positions.build_set_position_report_lines(record)

    assert any(line.startswith("End position:") for line in lines)
    end_line = next(line for line in lines if line.startswith("End position:"))
    assert "-122.901" in end_line
    assert "38.456" in end_line
    assert "(H)" in end_line
    assert "DJI_0050.JPG" in end_line


def test_build_set_report_lines_omits_positions_when_absent() -> None:
    """Omit start and end lines when the record has no position payloads."""
    record = minimal_set_record()
    lines = report_section_positions.build_set_position_report_lines(record)

    assert not any(line.startswith("Start position:") for line in lines)
    assert not any(line.startswith("End position:") for line in lines)


def test_build_set_report_lines_positions_appear_between_waypoint1_and_destination() -> None:
    """Place the position lines after waypoint-1 output and before destination text."""
    record = minimal_set_record(
        waypoint_1={"has_gps": True, "in_zone": True},
        start_position={
            "file": "DJI_0002.JPG",
            "lon": -122.900,
            "lat": 38.454,
            "block": "F",
        },
        end_position={
            "file": "DJI_0050.JPG",
            "lon": -122.901,
            "lat": 38.456,
            "block": "H",
        },
    )
    lines = reporting.build_set_report_lines(record)

    waypoint_idx = next(i for i, line in enumerate(lines) if line.startswith("Waypoint 1?:"))
    start_idx = next(i for i, line in enumerate(lines) if line.startswith("Start position:"))
    end_idx = next(i for i, line in enumerate(lines) if line.startswith("End position:"))
    dest_idx = next(i for i, line in enumerate(lines) if line.startswith("Destination:"))

    assert waypoint_idx < start_idx < end_idx < dest_idx
