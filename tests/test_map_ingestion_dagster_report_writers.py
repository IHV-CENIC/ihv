"""Tests for Dagster report artifact helpers."""

from __future__ import annotations

from pathlib import Path

from ingestion.dagster import dagster_artifact_io as artifact_io
from ingestion.dagster import dagster_report_writers as writers


def test_join_artifact_uri_handles_local_and_s3_roots(tmp_path: Path) -> None:
    """Artifact path joins should preserve local paths and S3 URI roots."""

    assert artifact_io.join_artifact_uri(tmp_path, "run", "part.json") == (
        tmp_path / "run" / "part.json"
    )
    assert (
        artifact_io.join_artifact_uri(
            "s3://ihv-cenic/root/",
            "/run/",
            "part.json",
        )
        == "s3://ihv-cenic/root/run/part.json"
    )


def test_partial_report_artifact_path_uses_shared_mapping_key(tmp_path: Path) -> None:
    """Per-set fan-out partials should use one shared key/path convention."""

    relative_set_path = "M3M/DCIM/DJI_202606171318/003"

    mapping_key = writers.set_mapping_key(relative_set_path)

    assert mapping_key.startswith("set_M3M_DCIM_DJI_202606171318_003_")
    assert len(mapping_key.rsplit("_", 1)[-1]) == 10
    assert (
        writers.partial_report_artifact_path(
            tmp_path,
            "run-123",
            relative_set_path,
        )
        == tmp_path / "run-123" / f"{mapping_key}.json"
    )
    assert (
        writers.partial_report_artifact_path(
            "s3://ihv-cenic/root/parts",
            "run-123",
            relative_set_path,
        )
        == f"s3://ihv-cenic/root/parts/run-123/{mapping_key}.json"
    )


def test_write_and_read_json_report_handles_local_paths(tmp_path: Path) -> None:
    """Local artifact writes should keep the existing stable JSON format."""

    path = tmp_path / "nested" / "report.json"

    artifact_io.write_json_report(path, {"ok": True})

    assert artifact_io.read_json_report(path) == {"ok": True}


def test_optional_json_report_helpers_keep_cache_io_best_effort(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Optional cache helpers should ignore missing, malformed, and unavailable entries."""

    path = tmp_path / "cache.json"

    assert artifact_io.read_optional_json_report(None) is None
    assert artifact_io.read_optional_json_report(path) is None

    artifact_io.write_optional_json_report(path, {"cached": True})

    assert artifact_io.read_optional_json_report(path) == {"cached": True}

    path.write_text("{not json", encoding="utf-8")

    assert artifact_io.read_optional_json_report(path) is None

    def unavailable(*_args, **_kwargs) -> None:
        raise RuntimeError("cache backend unavailable")

    monkeypatch.setattr(artifact_io, "read_json_report", unavailable)

    assert artifact_io.read_optional_json_report(path) is None

    monkeypatch.setattr(artifact_io, "write_json_report", unavailable)

    artifact_io.write_optional_json_report(path, {"cached": False})
