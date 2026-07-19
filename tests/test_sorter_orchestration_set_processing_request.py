"""Tests for sorter set-processing request construction."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from scripts.ihv_sorter.gps_assignment_sets import GpsAssignmentSettings
from scripts.ihv_sorter.models import SorterOutputPaths
from scripts.ihv_sorter.orchestration_set_processing import build_set_processing_request
from scripts.ihv_sorter.orchestration_support import SorterProgressTracker


def test_build_set_processing_request_maps_resolved_run_state(tmp_path: Path) -> None:
    """Build the per-set processing request from CLI args and resolved run state."""
    output_paths = SorterOutputPaths(
        report_text_path=tmp_path / "SORTED_2026-04-20.txt",
        json_report_path=tmp_path / "unsorted_media_report.json",
        progress_report_path=tmp_path / "unsorted_media_progress.json",
        previous_json_path=None,
    )
    progress = SorterProgressTracker(
        progress_path=output_paths.progress_report_path,
        unsorted_root=tmp_path / "unsorted",
        run_date="2026-04-20",
        source={"mode": "filesystem"},
        report_text_path=output_paths.report_text_path,
        json_report_path=output_paths.json_report_path,
    )
    gps_settings = GpsAssignmentSettings(
        s3ctx=None,
        block_polygons={},
        use_exiftool=False,
        exiftool_cmd="exiftool",
        sample_every=1,
        max_points=0,
        block_bounds=None,
        folder_density=0,
        force_sidecar_and_metadata=False,
    )
    inventory = {"M3M/file.jpg": {"path": "M3M/file.jpg"}}
    media_metadata = {"M3M/file.jpg": {"created_at": "2026-04-20T00:00:00Z"}}
    block_order = {"A": 0}

    request = build_set_processing_request(
        SimpleNamespace(date="2026-04-20", max_files_per_set=3),
        unsorted_root=tmp_path / "unsorted",
        output_paths=output_paths,
        gps_settings=gps_settings,
        inventory=inventory,
        media_metadata=media_metadata,
        block_order=block_order,
        progress=progress,
    )

    assert request.unsorted_root == tmp_path / "unsorted"
    assert request.report_text_path == output_paths.report_text_path
    assert request.default_date == "2026-04-20"
    assert request.max_files_per_set == 3
    assert request.gps_settings is gps_settings
    assert request.inventory is inventory
    assert request.media_metadata is media_metadata
    assert request.block_order is block_order
    assert request.progress is progress
