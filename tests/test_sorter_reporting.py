from __future__ import annotations

from pathlib import Path

from ihv_sorter import orchestration, reporting
from ihv_sorter.models import MediaSet


def test_build_set_report_lines_includes_failed_set() -> None:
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


def test_process_discovered_sets_continues_after_one_failure(
    tmp_path: Path,
    monkeypatch,
) -> None:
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

    set_reports = orchestration.process_discovered_sets(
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
    assert [record["set"] for record in set_reports] == ["set-1", "set-2", "set-3"]
    assert set_reports[1]["status"] == "failed"
    assert set_reports[1]["error"] == "download failed"
    assert len(appended_records) == 1
    assert appended_records[0]["status"] == "failed"
