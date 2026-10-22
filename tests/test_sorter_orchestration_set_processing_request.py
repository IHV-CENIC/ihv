"""Tests for sorter set-processing request construction."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from ingestion.sorter.gps_assignment_sets import GpsAssignmentSettings
from ingestion.sorter.models import SorterOutputPaths
from ingestion.sorter import sort_unsorted_media_by_block as entrypoint
from ingestion.sorter.orchestration_support import SorterProgressTracker


def test_entrypoint_passes_one_request_with_resolved_run_state(
    tmp_path: Path, monkeypatch
) -> None:
    """Keep CLI settings and shared object identities at the set-processing seam."""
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

    unsorted_root = tmp_path / "unsorted"
    seen = {}
    discovered = [object()]
    args = SimpleNamespace(date="2026-04-20", max_files_per_set=3, max_sets=None, source=[])
    monkeypatch.setattr(entrypoint, "parse_args", lambda: args)
    monkeypatch.setattr(
        entrypoint,
        "resolve_sorter_run_setup",
        lambda _: SimpleNamespace(
            input_context=SimpleNamespace(
                unsorted_root=unsorted_root, s3ctx=None, temp_dir_ctx=None
            ),
            output_paths=output_paths,
            progress=progress,
        ),
    )
    monkeypatch.setattr(entrypoint, "initialize_sorter_outputs", lambda *a, **kw: None)
    monkeypatch.setattr(entrypoint, "load_block_context", lambda: ({}, {}, block_order))
    monkeypatch.setattr(
        entrypoint,
        "prepare_sorter_inventory",
        lambda *a, **kw: (inventory, media_metadata, {}, {}),
    )
    monkeypatch.setattr(entrypoint, "discover_sorter_media_sets", lambda *a, **kw: discovered)
    monkeypatch.setattr(entrypoint, "write_discovered_sets_output", lambda *a, **kw: None)
    monkeypatch.setattr(
        entrypoint, "build_gps_assignment_settings", lambda *a, **kw: gps_settings
    )
    monkeypatch.setattr(entrypoint, "write_final_sorter_outputs", lambda _: None)
    monkeypatch.setattr(entrypoint, "count_reused_set_reports", lambda _: 0)

    def process(sets, *, request, previous_report):
        assert sets is discovered
        assert previous_report is None
        seen["request"] = request
        return []

    monkeypatch.setattr(entrypoint, "process_discovered_sets", process)
    assert entrypoint.main() == 0
    request = seen["request"]

    assert request.unsorted_root == tmp_path / "unsorted"
    assert request.report_text_path == output_paths.report_text_path
    assert request.default_date == "2026-04-20"
    assert request.max_files_per_set == 3
    assert request.gps_settings is gps_settings
    assert request.inventory is inventory
    assert request.media_metadata is media_metadata
    assert request.block_order is block_order
    assert request.progress is progress
