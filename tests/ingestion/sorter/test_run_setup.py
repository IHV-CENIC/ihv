"""Tests for the setup step of one sorter run."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from ingestion.sorter.sort_unsorted_media_by_block import resolve_sorter_run_setup


def _args(
    *,
    unsorted_root: Path,
    date: str = "2026-04-20",
) -> SimpleNamespace:
    """Build an argparse-like namespace for run-setup tests."""
    return SimpleNamespace(
        unsorted_root=str(unsorted_root),
        s3_endpoint_url=None,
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
    unsorted_root.mkdir()
    (unsorted_root / "unsorted_media_report.json").write_text("{}", encoding="utf-8")

    setup = resolve_sorter_run_setup(_args(unsorted_root=unsorted_root))

    assert setup.input_context.unsorted_root == unsorted_root.resolve()
    assert setup.input_context.s3_mode is False
    assert setup.outputs.report_text_path == unsorted_root / "SORTED_2026-04-20.txt"
    assert setup.outputs.previous_json_path == unsorted_root / "unsorted_media_report.json"
    assert setup.outputs.unsorted_root == unsorted_root.resolve()
    assert setup.outputs.source == {
        "mode": "filesystem",
        "path": str(unsorted_root.resolve()),
    }
    assert setup.outputs.json_report_path == unsorted_root / "unsorted_media_report.json"


def test_resolve_sorter_run_setup_rejects_missing_local_root(tmp_path: Path) -> None:
    """Propagate the local path validation failure from run setup."""
    with pytest.raises(SystemExit, match="Unsorted root not found"):
        resolve_sorter_run_setup(_args(unsorted_root=tmp_path / "missing"))
