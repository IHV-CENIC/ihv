"""Tests for the initial outputs of one sorter run."""

from __future__ import annotations

import json
from pathlib import Path

from ingestion.sorter.models import SorterOutputPaths
from ingestion.sorter.reports.run_outputs import SorterRunOutputs


def _output_paths(tmp_path: Path, *, previous_json_path: Path | None) -> SorterOutputPaths:
    """Build report paths for initial-output tests."""
    return SorterOutputPaths(
        report_text_path=tmp_path / "SORTED_2026-04-20.txt",
        json_report_path=tmp_path / "unsorted_media_report.json",
        progress_report_path=tmp_path / "unsorted_media_progress.json",
        previous_json_path=previous_json_path,
    )


def _progress(output_paths: SorterOutputPaths, unsorted_root: Path) -> SorterRunOutputs:
    """Build a progress tracker for initial-output tests."""
    return SorterRunOutputs(
        progress_path=output_paths.progress_report_path,
        unsorted_root=unsorted_root,
        run_date="2026-04-20",
        source={"mode": "filesystem", "path": str(unsorted_root)},
        report_text_path=output_paths.report_text_path,
        json_report_path=output_paths.json_report_path,
        previous_json_path=output_paths.previous_json_path,
    )


def test_initialize_sorter_outputs_loads_previous_report_and_starts_progress(
    tmp_path: Path,
) -> None:
    """Seed startup report outputs and return the previous JSON payload."""
    unsorted_root = tmp_path / "unsorted"
    previous_json_path = tmp_path / "previous.json"
    previous_json_path.write_text(
        json.dumps({"generated_at": "2026-04-19T00:00:00Z", "sets": []}),
        encoding="utf-8",
    )
    output_paths = _output_paths(tmp_path, previous_json_path=previous_json_path)

    previous_report = _progress(output_paths, unsorted_root).initialize()

    assert previous_report == {"generated_at": "2026-04-19T00:00:00Z", "sets": []}
    report_text = output_paths.report_text_path.read_text(encoding="utf-8")
    assert f"Unsorted root: {unsorted_root}" in report_text
    assert "Sets analyzed: pending" in report_text

    progress_payload = json.loads(
        output_paths.progress_report_path.read_text(encoding="utf-8")
    )
    assert progress_payload["status"] == "running"
    assert progress_payload["phase"] == "startup"
    assert progress_payload["message"] == "initializing sorter run"


def test_write_discovered_sets_output_rewrites_header_and_count(
    tmp_path: Path,
) -> None:
    """Rewrite the plaintext report once discovery has a final set count."""
    output_paths = _output_paths(tmp_path, previous_json_path=None)
    output_paths.report_text_path.write_text("old report\n", encoding="utf-8")
    unsorted_root = tmp_path / "unsorted"

    outputs = _progress(output_paths, unsorted_root)
    outputs.record_discovery(3)
    assert outputs.total_sets == 3

    report_text = output_paths.report_text_path.read_text(encoding="utf-8")
    assert "old report" not in report_text
    assert "Sets analyzed: 3" in report_text
    assert "Discovered sets: 3" in report_text
