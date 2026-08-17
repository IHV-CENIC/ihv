"""Regression tests for sorter failure records and orchestration flow."""

from __future__ import annotations

from pathlib import Path

from scripts.ihv_sorter import (
    orchestration_set_fresh,
    orchestration_set_processing,
    orchestration_set_results,
    orchestration_support,
    reporting_io,
    set_report_failures,
)
from scripts.ihv_sorter.gps_assignment_sets import GpsAssignmentSettings
from scripts.ihv_sorter.models import MediaSet

from sorter_reporting_support import build_media_set


def test_orchestration_modules_keep_sibling_owners_private() -> None:
    """Keep orchestration entrypoints separate from sibling module attributes."""

    assert "orchestration_set_fresh" not in orchestration_set_processing.__dict__
    assert "orchestration_set_results" not in orchestration_set_processing.__dict__
    assert set(orchestration_set_processing.__all__) == {
        "SorterSetProcessingRequest",
        "build_set_processing_request",
        "process_discovered_sets",
    }
    assert "orchestration_set_results" not in orchestration_set_fresh.__dict__
    assert set(orchestration_set_fresh.__all__) == {
        "media_files_for_analysis",
        "process_media_set_for_report",
    }


def test_report_emission_modules_expose_only_owned_operations() -> None:
    """Keep report-rendering, failure, and reuse helpers private to their owners."""

    for name in (
        "append_report_set",
        "build_failed_set_report_record",
        "media_set_relative_path",
    ):
        assert name not in orchestration_set_results.__dict__
    assert set(orchestration_set_results.__all__) == {
        "append_completed_set_report",
        "append_failed_set_report",
        "append_reused_set_report",
        "mark_set_processed",
    }
    assert "build_set_report_lines" not in reporting_io.__dict__
    assert "write_json_report" not in reporting_io.__dict__
    assert set(reporting_io.__all__) == {
        "append_change_summary",
        "append_report_set",
        "write_progress_update",
        "write_report_header",
    }


def test_build_failed_set_report_record_uses_complete_default_shape(tmp_path: Path) -> None:
    """Populate the failed-set record with the full default payload shape."""
    unsorted_root = tmp_path / "unsorted"
    media_set = build_media_set(
        unsorted_root,
        source="I360",
        set_name="set-1",
        mode="i360-video-set",
        file_names=["file-1.insv"],
    )

    first = set_report_failures.build_failed_set_report_record(
        media_set,
        unsorted_root=unsorted_root,
        error=RuntimeError("download failed"),
    )
    second = set_report_failures.build_failed_set_report_record(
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


def test_append_completed_set_report_appends_and_updates_progress(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Append a completed set record through the result owner and advance progress."""
    unsorted_root = tmp_path / "unsorted"
    report_path = tmp_path / "report.txt"
    progress_path = tmp_path / "progress.json"
    json_report_path = tmp_path / "report.json"
    appended_records: list[dict[str, object]] = []
    monkeypatch.setattr(
        orchestration_set_results,
        "_append_report_set",
        lambda report_path, set_record: appended_records.append(set_record),
    )
    progress = orchestration_support.SorterProgressTracker(
        progress_path=progress_path,
        unsorted_root=unsorted_root,
        run_date="2026-04-22",
        source={"mode": "filesystem"},
        report_text_path=report_path,
        json_report_path=json_report_path,
        total_sets=1,
    )
    set_record = {"set": "I360/set-1", "status": "complete"}

    result = orchestration_set_results.append_completed_set_report(
        set_record,
        report_text_path=report_path,
        progress=progress,
    )

    assert result is set_record
    assert appended_records == [set_record]
    assert progress.processed_sets == 1
    assert progress.current_file is None


def test_media_files_for_analysis_honors_zero_as_all_files(tmp_path: Path) -> None:
    """Treat non-positive sample limits as all media files in the set."""
    media_set = MediaSet(
        source="I360",
        mode="i360-video-set",
        set_path=tmp_path / "set",
        media_files=[tmp_path / "a.insv", tmp_path / "b.insv"],
    )

    assert (
        orchestration_set_fresh.media_files_for_analysis(
            media_set,
            max_files_per_set=0,
        )
        == media_set.media_files
    )
    assert orchestration_set_fresh.media_files_for_analysis(
        media_set,
        max_files_per_set=1,
    ) == [tmp_path / "a.insv"]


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
        media_set: MediaSet,
        _request: orchestration_set_processing.SorterSetProcessingRequest,
    ) -> dict[str, object]:
        """Simulate one failing middle set while letting the surrounding sets succeed."""
        processed_sets.append(media_set.set_path.name)
        if media_set.set_path.name == "set-2":
            raise RuntimeError("download failed")
        return {"set": media_set.set_path.name, "status": "complete"}

    monkeypatch.setattr(
        orchestration_set_fresh,
        "process_media_set_for_report",
        fake_process_media_set_for_report,
    )
    monkeypatch.setattr(
        orchestration_set_results,
        "_append_report_set",
        lambda report_path, set_record: appended_records.append(set_record),
    )

    progress = orchestration_support.SorterProgressTracker(
        progress_path=progress_path,
        unsorted_root=unsorted_root,
        run_date="2026-04-22",
        source={"mode": "filesystem"},
        report_text_path=report_path,
        json_report_path=json_report_path,
        total_sets=len(discovered_sets),
    )

    set_reports_result = orchestration_set_processing.process_discovered_sets(
        discovered_sets,
        request=orchestration_set_processing.SorterSetProcessingRequest(
            unsorted_root=unsorted_root,
            report_text_path=report_path,
            default_date="2026-04-22",
            max_files_per_set=0,
            gps_settings=GpsAssignmentSettings(
                s3ctx=None,
                block_polygons={},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
                folder_density=0,
                force_sidecar_and_metadata=False,
            ),
            inventory={},
            media_metadata={},
            block_order=None,
            progress=progress,
        ),
    )

    assert processed_sets == ["set-1", "set-2", "set-3"]
    assert [record["set"] for record in set_reports_result] == [
        "set-1",
        "set-2",
        "set-3",
    ]
    assert set_reports_result[1]["status"] == "failed"
    assert set_reports_result[1]["error"] == "download failed"
    assert len(appended_records) == 1
    assert appended_records[0]["status"] == "failed"


def test_process_discovered_sets_reuses_unchanged_previous_record(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Skip expensive processing when a previous successful set record is unchanged."""
    unsorted_root = tmp_path / "unsorted"
    unsorted_root.mkdir()
    report_path = tmp_path / "report.txt"
    progress_path = tmp_path / "progress.json"
    json_report_path = tmp_path / "report.json"

    reused_set = MediaSet(
        source="M3M",
        mode="folder-set",
        set_path=unsorted_root / "M3M" / "set-1",
        media_files=[unsorted_root / "M3M" / "set-1" / "file-1.jpg"],
    )
    fresh_set = MediaSet(
        source="M3M",
        mode="folder-set",
        set_path=unsorted_root / "M3M" / "set-2",
        media_files=[unsorted_root / "M3M" / "set-2" / "file-2.jpg"],
    )
    inventory = {
        "M3M/set-1/file-1.jpg": {
            "path": "M3M/set-1/file-1.jpg",
            "type": "file",
            "size": 10,
            "modified": "2026-06-02T00:00:00Z",
            "etag": None,
        },
        "M3M/set-2/file-2.jpg": {
            "path": "M3M/set-2/file-2.jpg",
            "type": "file",
            "size": 11,
            "modified": "2026-06-03T00:00:00Z",
            "etag": None,
        },
    }
    previous_report = {
        "generated_at": "2026-06-02T01:00:00Z",
        "inventory": {"M3M/set-1/file-1.jpg": inventory["M3M/set-1/file-1.jpg"]},
        "sets": [{"set": "M3M/set-1", "assigned_blocks": "A"}],
    }

    processed_sets: list[str] = []
    appended_records: list[dict[str, object]] = []

    def fake_process_media_set_for_report(
        media_set: MediaSet,
        _request: orchestration_set_processing.SorterSetProcessingRequest,
    ) -> dict[str, object]:
        """Record only sets that are actually processed."""
        processed_sets.append(media_set.set_path.name)
        progress.processed_sets += 1
        return {"set": media_set.set_path.relative_to(unsorted_root).as_posix()}

    monkeypatch.setattr(
        orchestration_set_fresh,
        "process_media_set_for_report",
        fake_process_media_set_for_report,
    )
    monkeypatch.setattr(
        orchestration_set_results,
        "_append_report_set",
        lambda report_path, set_record: appended_records.append(set_record),
    )

    progress = orchestration_support.SorterProgressTracker(
        progress_path=progress_path,
        unsorted_root=unsorted_root,
        run_date="2026-06-10",
        source={"mode": "filesystem"},
        report_text_path=report_path,
        json_report_path=json_report_path,
        total_sets=2,
    )

    set_reports_result = orchestration_set_processing.process_discovered_sets(
        [reused_set, fresh_set],
        request=orchestration_set_processing.SorterSetProcessingRequest(
            unsorted_root=unsorted_root,
            report_text_path=report_path,
            default_date="2026-06-10",
            max_files_per_set=0,
            gps_settings=GpsAssignmentSettings(
                s3ctx=None,
                block_polygons={},
                use_exiftool=False,
                exiftool_cmd="exiftool",
                sample_every=1,
                max_points=0,
                block_bounds=None,
                folder_density=0,
                force_sidecar_and_metadata=False,
            ),
            inventory=inventory,
            media_metadata={},
            block_order=None,
            progress=progress,
        ),
        previous_report=previous_report,
    )

    assert processed_sets == ["set-2"]
    assert progress.processed_sets == 2
    assert set_reports_result[0]["reused_from_previous_report"] is True
    assert set_reports_result[1]["set"] == "M3M/set-2"
    assert [record["set"] for record in appended_records] == ["M3M/set-1"]
