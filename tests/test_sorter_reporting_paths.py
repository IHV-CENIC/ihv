"""Tests for sorter report path and payload helpers."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from ihv_sorter.reporting_payload import build_json_report_payload
from ihv_sorter.reporting_paths import build_source_payload, resolve_output_paths


def _args(**kwargs: object) -> SimpleNamespace:
    """Build a minimal argparse-like namespace for path resolution tests."""
    defaults = {
        "output": None,
        "date": "2026-04-20",
        "json_output": None,
        "progress_json_output": None,
        "previous_json": None,
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def test_resolve_output_paths_disambiguates_local_report_name(tmp_path: Path) -> None:
    """Disambiguate the plaintext report name when the default path already exists."""
    unsorted_root = tmp_path / "unsorted"
    unsorted_root.mkdir()
    (unsorted_root / "SORTED_2026-04-20.txt").write_text("existing", encoding="utf-8")
    (unsorted_root / "unsorted_media_report.json").write_text("{}", encoding="utf-8")

    output_paths = resolve_output_paths(
        _args(),
        unsorted_root=unsorted_root,
        s3_mode=False,
    )

    assert output_paths.report_text_path == unsorted_root / "SORTED_2026-04-20 2.txt"
    assert output_paths.json_report_path == unsorted_root / "unsorted_media_report.json"
    assert output_paths.progress_report_path == unsorted_root / "unsorted_media_progress.json"
    assert output_paths.previous_json_path == output_paths.json_report_path


def test_resolve_output_paths_uses_cwd_for_s3_mode(tmp_path: Path, monkeypatch) -> None:
    """Anchor S3-mode outputs in the current working directory instead of the source root."""
    monkeypatch.chdir(tmp_path)

    output_paths = resolve_output_paths(
        _args(),
        unsorted_root=tmp_path / "ignored",
        s3_mode=True,
    )

    assert output_paths.report_text_path == tmp_path / "SORTED_2026-04-20.txt"
    assert output_paths.json_report_path == tmp_path / "unsorted_media_report.json"
    assert output_paths.progress_report_path == tmp_path / "unsorted_media_progress.json"
    assert output_paths.previous_json_path is None


def test_build_source_payload_and_json_payload(tmp_path: Path) -> None:
    """Emit filesystem and S3 JSON payload shapes with the expected metadata fields."""
    filesystem_source = build_source_payload(tmp_path, None)
    assert filesystem_source == {"mode": "filesystem", "path": str(tmp_path)}

    s3_source = build_source_payload(
        tmp_path,
        SimpleNamespace(bucket="bucket", prefix="prefix", endpoint_url="https://example"),
    )
    assert s3_source == {
        "mode": "s3",
        "bucket": "bucket",
        "prefix": "prefix",
        "endpoint_url": "https://example",
    }

    filesystem_payload = build_json_report_payload(
        tmp_path,
        run_date="2026-04-20",
        report_text_path=tmp_path / "SORTED_2026-04-20.txt",
        inventory_summary={"files": 1},
        inventory={},
        tree={},
        changes={"added": [], "changed": [], "deleted": []},
        set_reports=[],
        processed_sets=0,
        source=filesystem_source,
        media_metadata={"ignored": {"value": 1}},
    )
    assert filesystem_payload["schema_version"] == 3
    assert "media_metadata" not in filesystem_payload
    assert filesystem_payload["processing_summary"] == {
        "total_sets": 0,
        "handled_sets": 0,
        "fresh_sets": 0,
        "reused_sets": 0,
    }

    s3_payload = build_json_report_payload(
        tmp_path,
        run_date="2026-04-20",
        report_text_path=tmp_path / "SORTED_2026-04-20.txt",
        inventory_summary={"files": 1},
        inventory={},
        tree={},
        changes={"added": [], "changed": [], "deleted": []},
        set_reports=[{"set": "cached", "reused_from_previous_report": True}],
        processed_sets=1,
        source=s3_source,
        media_metadata={"cached": {"value": 2}},
    )
    assert s3_payload["media_metadata"] == {"cached": {"value": 2}}
    assert s3_payload["processing_summary"]["fresh_sets"] == 0
    assert s3_payload["processing_summary"]["reused_sets"] == 1
