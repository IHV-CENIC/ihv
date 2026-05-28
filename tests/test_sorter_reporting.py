"""Regression tests for sorter report rendering and set-record helpers."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from ihv_sorter import orchestration, reporting, set_reports
from ihv_sorter.models import FileAssignment, MediaSet
from ihv_sorter.set_date_resolution import SetDateInfo


def test_build_set_report_lines_includes_failed_set() -> None:
    """Render the expected plaintext lines for a failed set record."""
    lines = reporting.build_set_report_lines(
        {
            "set": "I360/DCIM/Camera01/VID_20251003_142015_00_014.insv",
            "status": "failed",
            "timestamp": "2026-04-22 08:39:17",
            "source": "I360",
            "mode": "i360-video-set",
            "error": "Failed to download s3://bucket/object after 3 attempts",
        }
    )

    assert lines == [
        "Set: I360/DCIM/Camera01/VID_20251003_142015_00_014.insv",
        "Status: failed",
        "Timestamp: 2026-04-22 08:39:17",
        "Source: I360",
        "Mode: i360-video-set",
        "Error: Failed to download s3://bucket/object after 3 attempts",
    ]


def test_build_failed_set_report_record_uses_complete_default_shape(tmp_path: Path) -> None:
    """Populate the failed-set record with the full default payload shape."""
    unsorted_root = tmp_path / "unsorted"
    set_path = unsorted_root / "I360" / "set-1"
    set_path.mkdir(parents=True)
    media_set = MediaSet(
        source="I360",
        mode="i360-video-set",
        set_path=set_path,
        media_files=[set_path / "file-1.insv"],
    )

    first = set_reports.build_failed_set_report_record(
        media_set,
        unsorted_root=unsorted_root,
        error=RuntimeError("download failed"),
    )
    second = set_reports.build_failed_set_report_record(
        media_set,
        unsorted_root=unsorted_root,
        error=RuntimeError("metadata failed"),
    )

    assert first["set"] == "I360/set-1"
    assert first["status"] == "failed"
    assert first["error"] == "download failed"
    assert first["assigned_blocks"] == "UNKNOWN"
    assert first["primary_block"] == "UNKNOWN"
    assert first["files_analyzed"] == 0
    assert first["set_date"] == ""
    assert first["destination"] == ""
    assert first["routing_note"] == ""
    assert first["gps_seam"] is None
    assert first["filename_chunks"] == []
    assert first["assignment_stats"] == {
        "direct_assignments": 0,
        "inferred_assignments": 0,
        "unknown_assignments": 0,
    }
    assert first["inferred_assignments"] == 0
    assert first["nearest_unknown_block"] is None
    assert set(first["set_created"]) == {
        "date",
        "resolved_via",
        "metadata_date",
        "metadata_source",
        "metadata_file",
        "filename_date",
        "filename_source",
        "filename_file",
        "last_modified_date",
        "last_modified_source",
        "last_modified_file",
        "discrepancy_note",
    }
    assert first["set_created"] is not second["set_created"]
    assert first["filename_chunks"] is not second["filename_chunks"]
    assert first["assignment_stats"] is not second["assignment_stats"]


def test_process_discovered_sets_continues_after_one_failure(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Continue processing later sets when one discovered set raises an error."""
    unsorted_root = tmp_path / "unsorted"
    unsorted_root.mkdir()
    report_path = tmp_path / "report.txt"
    progress_path = tmp_path / "progress.json"
    json_report_path = tmp_path / "report.json"

    discovered_sets = [
        MediaSet(
            source="I360",
            mode="i360-video-set",
            set_path=unsorted_root / "set-1",
            media_files=[unsorted_root / "set-1" / "file-1.insv"],
        ),
        MediaSet(
            source="I360",
            mode="i360-video-set",
            set_path=unsorted_root / "set-2",
            media_files=[unsorted_root / "set-2" / "file-2.insv"],
        ),
        MediaSet(
            source="I360",
            mode="i360-video-set",
            set_path=unsorted_root / "set-3",
            media_files=[unsorted_root / "set-3" / "file-3.insv"],
        ),
    ]

    processed_sets: list[str] = []
    appended_records: list[dict[str, object]] = []

    def fake_process_media_set_for_report(
        media_set: MediaSet, **kwargs: object
    ) -> dict[str, object]:
        processed_sets.append(media_set.set_path.name)
        if media_set.set_path.name == "set-2":
            raise RuntimeError("download failed")
        return {"set": media_set.set_path.name, "status": "complete"}

    monkeypatch.setattr(
        orchestration,
        "process_media_set_for_report",
        fake_process_media_set_for_report,
    )
    monkeypatch.setattr(
        orchestration.REPORTING_IO,
        "append_report_set",
        lambda report_path, set_record: appended_records.append(set_record),
    )
    monkeypatch.setattr(
        orchestration.REPORTING_IO,
        "write_progress_update",
        lambda *args, **kwargs: None,
    )

    progress = orchestration.SorterProgressTracker(
        progress_path=progress_path,
        unsorted_root=unsorted_root,
        run_date="2026-04-22",
        source={"mode": "filesystem"},
        report_text_path=report_path,
        json_report_path=json_report_path,
        total_sets=len(discovered_sets),
    )

    set_reports_result = orchestration.process_discovered_sets(
        discovered_sets,
        unsorted_root=unsorted_root,
        report_text_path=report_path,
        fallback_date="2026-04-22",
        max_files_per_set=0,
        s3ctx=None,
        block_polygons={},
        use_exiftool=False,
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=0,
        block_bounds=None,
        folder_density=0,
        force_sidecar_and_metadata=False,
        inventory={},
        media_metadata={},
        block_order=None,
        progress=progress,
    )

    assert processed_sets == ["set-1", "set-2", "set-3"]
    assert [record["set"] for record in set_reports_result] == ["set-1", "set-2", "set-3"]
    assert set_reports_result[1]["status"] == "failed"
    assert set_reports_result[1]["error"] == "download failed"
    assert len(appended_records) == 1
    assert appended_records[0]["status"] == "failed"


# ---------------------------------------------------------------------------
# M3M waypoint-1 zone helpers
# ---------------------------------------------------------------------------


def test_is_in_m3m_waypoint1_zone_true_for_point_inside() -> None:
    """Treat points inside the waypoint-1 polygon as in-zone."""
    # A point squarely between H2 and I blocks
    assert set_reports.is_in_m3m_waypoint1_zone(-122.899, 38.455) is True


def test_is_in_m3m_waypoint1_zone_false_for_point_outside() -> None:
    """Reject points that are far outside the waypoint-1 polygon."""
    # A point far from the H2/I area
    assert set_reports.is_in_m3m_waypoint1_zone(-122.7, 38.5) is False


# ---------------------------------------------------------------------------
# build_set_report_record — waypoint_1 field
# ---------------------------------------------------------------------------


def _minimal_date_info() -> SetDateInfo:
    """Build the smallest valid set-created record for report tests."""
    return SetDateInfo(
        created_date="2026-04-25",
        resolved_via="",
        metadata_date=None,
        metadata_source=None,
        metadata_file=None,
        filename_date=None,
        filename_source=None,
        filename_file=None,
        last_modified_date=None,
        last_modified_source=None,
        last_modified_file=None,
        discrepancy_note=None,
    )


def _minimal_m3m_assignment() -> FileAssignment:
    """Build a minimal M3M assignment record with no resolved GPS block."""
    return FileAssignment(
        file_name="DJI_0001.JPG",
        dominant_block="UNKNOWN",
        point_count=0,
        block_counts=Counter(),
        point_blocks=[],
    )


def test_build_set_report_record_waypoint1_true_for_m3m_point_in_zone(
    tmp_path: Path,
) -> None:
    """Mark waypoint 1 as present and in-zone for M3M sets with a matching point."""
    (tmp_path / "M3M" / "set1").mkdir(parents=True)
    media_set = MediaSet(
        source="m3m",
        mode="folder-set",
        set_path=tmp_path / "M3M" / "set1",
        media_files=[tmp_path / "M3M" / "set1" / "DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [_minimal_m3m_assignment()],
        _minimal_date_info(),
        waypoint_1_point=(-122.899, 38.455),
    )

    assert record["waypoint_1"] == {"has_gps": True, "in_zone": True}


def test_build_set_report_record_waypoint1_false_for_m3m_point_outside_zone(
    tmp_path: Path,
) -> None:
    """Mark waypoint 1 as present but out of zone when the point misses the polygon."""
    (tmp_path / "M3M" / "set1").mkdir(parents=True)
    media_set = MediaSet(
        source="m3m",
        mode="folder-set",
        set_path=tmp_path / "M3M" / "set1",
        media_files=[tmp_path / "M3M" / "set1" / "DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [_minimal_m3m_assignment()],
        _minimal_date_info(),
        waypoint_1_point=(-122.7, 38.5),
    )

    assert record["waypoint_1"] == {"has_gps": True, "in_zone": False}


def test_build_set_report_record_waypoint1_no_gps_when_point_is_none(
    tmp_path: Path,
) -> None:
    """Mark waypoint 1 as lacking GPS when no point is provided."""
    (tmp_path / "M3M" / "set1").mkdir(parents=True)
    media_set = MediaSet(
        source="m3m",
        mode="folder-set",
        set_path=tmp_path / "M3M" / "set1",
        media_files=[tmp_path / "M3M" / "set1" / "DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [_minimal_m3m_assignment()],
        _minimal_date_info(),
        waypoint_1_point=None,
    )

    assert record["waypoint_1"] == {"has_gps": False, "in_zone": None}


def test_build_set_report_record_no_waypoint1_for_non_m3m_set(
    tmp_path: Path,
) -> None:
    """Omit the waypoint-1 block entirely for non-M3M sources."""
    (tmp_path / "mini" / "set1").mkdir(parents=True)
    media_set = MediaSet(
        source="mini",
        mode="folder-set",
        set_path=tmp_path / "mini" / "set1",
        media_files=[tmp_path / "mini" / "set1" / "DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [_minimal_m3m_assignment()],
        _minimal_date_info(),
        waypoint_1_point=(-122.899, 38.455),
    )

    assert "waypoint_1" not in record


def test_build_set_report_record_waypoint1_present_when_source_is_uppercase_m3m(
    tmp_path: Path,
) -> None:
    """Treat uppercase `M3M` sources the same as lowercase `m3m` for waypoint logic."""
    # Regression: scan_discovery used to pass source_dir.name (e.g. "M3M") directly,
    # so the == "m3m" check never matched and waypoint_1 was silently omitted.
    (tmp_path / "M3M" / "set1").mkdir(parents=True)
    media_set = MediaSet(
        source="M3M",
        mode="folder-set",
        set_path=tmp_path / "M3M" / "set1",
        media_files=[tmp_path / "M3M" / "set1" / "DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        [_minimal_m3m_assignment()],
        _minimal_date_info(),
        waypoint_1_point=(-122.899, 38.455),
    )

    # With "M3M" source the waypoint_1 block should still be populated
    assert "waypoint_1" in record


# ---------------------------------------------------------------------------
# build_set_report_lines — waypoint_1 text output
# ---------------------------------------------------------------------------


def _minimal_set_record(**overrides: object) -> dict[str, object]:
    """Build the smallest report record payload needed for line-rendering tests."""
    base: dict[str, object] = {
        "set": "M3M/DJI_001",
        "set_date": "2026-04-25",
        "set_created": {},
        "assigned_blocks": "UNKNOWN",
        "primary_block": "UNKNOWN",
        "files_analyzed": 1,
        "routing_note": "",
        "nearest_unknown_block": None,
        "destination": "IHV_BLOCKS/UNKNOWN/2026-04-25/M3M/DJI_001",
        "filename_chunks": [],
        "gps_seam": None,
    }
    base.update(overrides)
    return base


def test_build_set_report_lines_waypoint1_true() -> None:
    """Render a positive waypoint-1 status when the record is in-zone."""
    record = _minimal_set_record(waypoint_1={"has_gps": True, "in_zone": True})
    lines = reporting.build_set_report_lines(record)
    assert "Waypoint 1?: true" in lines


def test_build_set_report_lines_waypoint1_false_out_of_zone() -> None:
    """Render a negative waypoint-1 status without the no-GPS suffix when out of zone."""
    record = _minimal_set_record(waypoint_1={"has_gps": True, "in_zone": False})
    lines = reporting.build_set_report_lines(record)
    assert "Waypoint 1?: false" in lines
    assert "Waypoint 1?: false (no GPS)" not in lines


def test_build_set_report_lines_waypoint1_false_no_gps() -> None:
    """Render the no-GPS waypoint-1 text when the record has no waypoint coordinates."""
    record = _minimal_set_record(waypoint_1={"has_gps": False, "in_zone": None})
    lines = reporting.build_set_report_lines(record)
    assert "Waypoint 1?: false (no GPS)" in lines


def test_build_set_report_lines_no_waypoint1_when_field_absent() -> None:
    """Omit waypoint-1 text entirely when the field is absent from the record."""
    record = _minimal_set_record()
    lines = reporting.build_set_report_lines(record)
    assert not any(line.startswith("Waypoint 1?:") for line in lines)


# ---------------------------------------------------------------------------
# build_set_position_records helper
# ---------------------------------------------------------------------------


def _m3m_assignment_with_gps(
    file_name: str, lon: float, lat: float, block: str = "G"
) -> FileAssignment:
    """Build a minimal M3M assignment record that includes one GPS point."""
    a = FileAssignment(
        file_name=file_name,
        dominant_block=block,
        point_count=1,
        block_counts=Counter({block: 1}),
        point_blocks=[block],
        gps_point=(lon, lat),
    )
    return a


def test_build_set_position_records_start_and_end_with_gps() -> None:
    """Pick the first and last GPS-tagged assignments as start and end positions."""
    assignments = [
        _m3m_assignment_with_gps("DJI_0001.JPG", -122.900, 38.454, "F"),
        _m3m_assignment_with_gps("DJI_0002.JPG", -122.901, 38.455, "G"),
        _m3m_assignment_with_gps("DJI_0003.JPG", -122.902, 38.456, "H"),
    ]

    start, end = set_reports.build_set_position_records(assignments)

    assert start == {"file": "DJI_0001.JPG", "lon": -122.900, "lat": 38.454, "block": "F"}
    assert end == {"file": "DJI_0003.JPG", "lon": -122.902, "lat": 38.456, "block": "H"}


def test_build_set_position_records_skips_first_for_start_when_flag_set() -> None:
    """Skip the first GPS point when waypoint-1 logic reserves it for a launch marker."""
    assignments = [
        _m3m_assignment_with_gps("DJI_0001.JPG", -122.899, 38.455, "WP"),
        _m3m_assignment_with_gps("DJI_0002.JPG", -122.900, 38.454, "F"),
        _m3m_assignment_with_gps("DJI_0003.JPG", -122.902, 38.456, "H"),
    ]

    start, end = set_reports.build_set_position_records(assignments, skip_first_for_start=True)

    assert start is not None
    assert start["file"] == "DJI_0002.JPG"
    assert start["block"] == "F"
    assert end is not None
    assert end["file"] == "DJI_0003.JPG"


def test_build_set_position_records_returns_none_when_no_gps() -> None:
    """Return no start or end positions when every assignment lacks GPS data."""
    assignments = [_minimal_m3m_assignment(), _minimal_m3m_assignment()]

    start, end = set_reports.build_set_position_records(assignments)

    assert start is None
    assert end is None


def test_build_set_position_records_uses_only_entry_when_skip_and_single() -> None:
    """With skip_first_for_start=True but only one GPS entry, still use it."""
    assignments = [_m3m_assignment_with_gps("DJI_0001.JPG", -122.900, 38.454, "F")]

    start, end = set_reports.build_set_position_records(assignments, skip_first_for_start=True)

    assert start is not None
    assert start["file"] == "DJI_0001.JPG"
    assert end is not None
    assert end["file"] == "DJI_0001.JPG"


# ---------------------------------------------------------------------------
# build_set_report_record — start_position / end_position fields
# ---------------------------------------------------------------------------


def test_build_set_report_record_includes_start_and_end_position(
    tmp_path: Path,
) -> None:
    """Store start and end position payloads on the set record when GPS is present."""
    (tmp_path / "M3M" / "set1").mkdir(parents=True)
    media_set = MediaSet(
        source="m3m",
        mode="folder-set",
        set_path=tmp_path / "M3M" / "set1",
        media_files=[
            tmp_path / "M3M" / "set1" / "DJI_0001.JPG",
            tmp_path / "M3M" / "set1" / "DJI_0050.JPG",
        ],
    )
    assignments = [
        _m3m_assignment_with_gps("DJI_0001.JPG", -122.900, 38.454, "F"),
        _m3m_assignment_with_gps("DJI_0050.JPG", -122.902, 38.456, "H"),
    ]

    record = set_reports.build_set_report_record(
        tmp_path, media_set, assignments, _minimal_date_info()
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
    (tmp_path / "M3M" / "set1").mkdir(parents=True)
    media_set = MediaSet(
        source="m3m",
        mode="folder-set",
        set_path=tmp_path / "M3M" / "set1",
        media_files=[
            tmp_path / "M3M" / "set1" / "DJI_0001.JPG",
            tmp_path / "M3M" / "set1" / "DJI_0002.JPG",
        ],
    )
    assignments = [
        _m3m_assignment_with_gps("DJI_0001.JPG", -122.899, 38.455, "WP"),
        _m3m_assignment_with_gps("DJI_0002.JPG", -122.900, 38.454, "F"),
    ]

    # waypoint_1_point inside zone → waypoint_1.in_zone=True → skip first for start
    record = set_reports.build_set_report_record(
        tmp_path,
        media_set,
        assignments,
        _minimal_date_info(),
        waypoint_1_point=(-122.899, 38.455),
    )

    assert record["start_position"]["file"] == "DJI_0002.JPG"
    assert record["end_position"]["file"] == "DJI_0002.JPG"


def test_build_set_report_record_no_positions_when_no_gps(
    tmp_path: Path,
) -> None:
    """Omit position payloads entirely when the assignments have no GPS points."""
    (tmp_path / "M3M" / "set1").mkdir(parents=True)
    media_set = MediaSet(
        source="m3m",
        mode="folder-set",
        set_path=tmp_path / "M3M" / "set1",
        media_files=[tmp_path / "M3M" / "set1" / "DJI_0001.JPG"],
    )

    record = set_reports.build_set_report_record(
        tmp_path, media_set, [_minimal_m3m_assignment()], _minimal_date_info()
    )

    assert "start_position" not in record
    assert "end_position" not in record


# ---------------------------------------------------------------------------
# build_set_report_lines — start_position / end_position text output
# ---------------------------------------------------------------------------


def test_build_set_report_lines_includes_start_position() -> None:
    """Render the start-position line when the record includes a start payload."""
    record = _minimal_set_record(
        start_position={"file": "DJI_0001.JPG", "lon": -122.9, "lat": 38.454, "block": "F"}
    )
    lines = reporting.build_set_report_lines(record)

    assert any(line.startswith("Start position:") for line in lines)
    start_line = next(line for line in lines if line.startswith("Start position:"))
    assert "-122.9" in start_line
    assert "38.454" in start_line
    assert "(F)" in start_line
    assert "DJI_0001.JPG" in start_line


def test_build_set_report_lines_includes_end_position() -> None:
    """Render the end-position line when the record includes an end payload."""
    record = _minimal_set_record(
        end_position={"file": "DJI_0050.JPG", "lon": -122.901, "lat": 38.456, "block": "H"}
    )
    lines = reporting.build_set_report_lines(record)

    assert any(line.startswith("End position:") for line in lines)
    end_line = next(line for line in lines if line.startswith("End position:"))
    assert "-122.901" in end_line
    assert "38.456" in end_line
    assert "(H)" in end_line
    assert "DJI_0050.JPG" in end_line


def test_build_set_report_lines_omits_positions_when_absent() -> None:
    """Omit start and end lines when the record has no position payloads."""
    record = _minimal_set_record()
    lines = reporting.build_set_report_lines(record)

    assert not any(line.startswith("Start position:") for line in lines)
    assert not any(line.startswith("End position:") for line in lines)


def test_build_set_report_lines_positions_appear_between_waypoint1_and_destination() -> None:
    """Place the position lines after waypoint-1 output and before destination text."""
    record = _minimal_set_record(
        waypoint_1={"has_gps": True, "in_zone": True},
        start_position={"file": "DJI_0002.JPG", "lon": -122.900, "lat": 38.454, "block": "F"},
        end_position={"file": "DJI_0050.JPG", "lon": -122.901, "lat": 38.456, "block": "H"},
    )
    lines = reporting.build_set_report_lines(record)

    waypoint_idx = next(i for i, ln in enumerate(lines) if ln.startswith("Waypoint 1?:"))
    start_idx = next(i for i, ln in enumerate(lines) if ln.startswith("Start position:"))
    end_idx = next(i for i, ln in enumerate(lines) if ln.startswith("End position:"))
    dest_idx = next(i for i, ln in enumerate(lines) if ln.startswith("Destination:"))

    assert waypoint_idx < start_idx < end_idx < dest_idx
