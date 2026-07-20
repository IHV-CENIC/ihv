"""Tests for sorter orchestration run setup."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.ihv_sorter.orchestration_run_setup import resolve_sorter_run_setup


def _args(
    *,
    unsorted_root: Path,
    boundary_source: Path,
    date: str = "2026-04-20",
) -> SimpleNamespace:
    """Build an argparse-like namespace for run-setup tests."""
    return SimpleNamespace(
        unsorted_root=str(unsorted_root),
        s3_endpoint_url=None,
        boundary_source=boundary_source,
        date=date,
        output=None,
        json_output=None,
        progress_json_output=None,
        previous_json=None,
    )


def test_resolve_sorter_run_setup_builds_local_paths_and_progress(
    tmp_path: Path,
) -> None:
    """Resolve local input, output paths, and progress state through the setup owner."""
    unsorted_root = tmp_path / "unsorted"
    boundary_source = tmp_path / "boundaries.kmz"
    unsorted_root.mkdir()
    boundary_source.write_bytes(b"PK")
    (unsorted_root / "unsorted_media_report.json").write_text("{}", encoding="utf-8")

    setup = resolve_sorter_run_setup(
        _args(unsorted_root=unsorted_root, boundary_source=boundary_source)
    )

    assert setup.input_context.unsorted_root == unsorted_root.resolve()
    assert setup.input_context.s3_mode is False
    assert setup.boundary_source == boundary_source.resolve()
    assert setup.output_paths.report_text_path == unsorted_root / "SORTED_2026-04-20.txt"
    assert (
        setup.output_paths.previous_json_path == unsorted_root / "unsorted_media_report.json"
    )
    assert setup.progress.unsorted_root == unsorted_root.resolve()
    assert setup.progress.source == {
        "mode": "filesystem",
        "path": str(unsorted_root.resolve()),
    }
    assert setup.progress.report_text_path == setup.output_paths.report_text_path


def test_resolve_sorter_run_setup_rejects_missing_local_root(tmp_path: Path) -> None:
    """Propagate the local path validation failure from run setup."""
    boundary_source = tmp_path / "boundaries.kmz"
    boundary_source.write_bytes(b"PK")

    with pytest.raises(SystemExit, match="Unsorted root not found"):
        resolve_sorter_run_setup(
            _args(unsorted_root=tmp_path / "missing", boundary_source=boundary_source)
        )
