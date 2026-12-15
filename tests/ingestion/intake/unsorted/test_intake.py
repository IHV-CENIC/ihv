"""Tests for top-level unsorted-intake orchestration and its CLI path."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ingestion.intake.unsorted import report as unsorted_intake
from ingestion.intake.unsorted import options as unsorted_intake_options
from ingestion.commands.cli import main as ingestion_main
from ingestion.intake.unsorted.report import (
    build_unsorted_media_intake_report,
    build_unsorted_media_intake_report_for_set,
    discover_unsorted_media_intake_sets,
)
from ingestion.intake.unsorted.options import UnsortedIntakeOptions


def _s3_object(key: str, *, size: int) -> dict[str, object]:
    """Build a minimal S3 inventory object for unsorted-intake workflow tests."""

    return {
        "Key": key,
        "Size": size,
        "LastModified": "2026-03-26T02:04:45+00:00",
        "ETag": '"etag-1"',
    }


def test_unsorted_intake_exposes_only_intake_operations() -> None:
    """Intake orchestration should not re-export options or implementation helpers."""

    for name in (
        "EmbeddedGpsLoader",
        "S3ObjectLister",
        "build_set_records",
        "listed_unsorted_objects",
        "parse_s3_uri",
        "unsorted_group_path",
        "write_json",
        "write_unsorted_media_intake_report",
        "DEFAULT_SORTED_PREFIX",
        "DEFAULT_UNSORTED_MEDIA_URI",
        "UnsortedIntakeOptions",
    ):
        assert name not in unsorted_intake.__dict__
    assert set(unsorted_intake.__all__) == {
        "build_unsorted_media_intake_report",
        "build_unsorted_media_intake_report_for_set",
        "discover_unsorted_media_intake_sets",
        "merge_unsorted_media_intake_reports",
    }
    assert set(unsorted_intake_options.__all__) == {
        "DEFAULT_SORTED_PREFIX",
        "DEFAULT_UNSORTED_MEDIA_URI",
        "UnsortedIntakeOptions",
    }
    assert "dataclass" not in unsorted_intake_options.__dict__


def test_unsorted_intake_splits_mini_folder_into_timestamp_sets() -> None:
    """Mini folders may contain multiple video sets sharing one DCIM subfolder."""

    prefix = "IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001"

    def fake_lister(
        bucket: str,
        prefix_arg: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert prefix_arg == "IHV_UPLOAD/_unsorted"
        assert endpoint_url is None
        return [
            _s3_object(f"{prefix}/DJI_20251214155315_0002_D.LRF", size=10),
            _s3_object(f"{prefix}/DJI_20251214155315_0002_D.SRT", size=5),
            _s3_object(f"{prefix}/DJI_20251214155315_0002_D.MP4", size=30),
            _s3_object(f"{prefix}/DJI_20251214155315_0002_D.JPG", size=20),
            _s3_object(f"{prefix}/DJI_20251214155700_0003_D.LRF", size=10),
            _s3_object(f"{prefix}/DJI_20251214155700_0003_D.SRT", size=5),
            _s3_object(f"{prefix}/DJI_20251214155700_0003_D.MP4", size=30),
        ]

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(uri="s3://ihv-cenic/IHV_UPLOAD/_unsorted/"),
        object_lister=fake_lister,
    )
    discovered = discover_unsorted_media_intake_sets(
        UnsortedIntakeOptions(uri="s3://ihv-cenic/IHV_UPLOAD/_unsorted/"),
        object_lister=fake_lister,
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002",
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155700_0003",
    ]
    assert discovered == [
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002",
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155700_0003",
    ]
    first_set = report["sets"][0]
    second_set = report["sets"][1]
    assert first_set["extracted_metadata"]["set_name"] == "DJI_20251214155315_0002"
    assert first_set["extracted_metadata"]["capture_date"] == "2025-12-14"
    assert first_set["extracted_metadata"]["capture_date_source"] == "filename"
    assert second_set["extracted_metadata"]["capture_date"] == "2025-12-14"
    assert first_set["classification"]["asset_class"] == "drone_rgb_video"
    assert first_set["extracted_metadata"]["media_kind_counts"] == {
        "image": 1,
        "metadata": 1,
        "video": 2,
    }
    assert [item["file_name"] for item in first_set["files"]] == [
        "DJI_20251214155315_0002_D.JPG",
        "DJI_20251214155315_0002_D.LRF",
        "DJI_20251214155315_0002_D.MP4",
        "DJI_20251214155315_0002_D.SRT",
    ]
    assert second_set["extracted_metadata"]["set_name"] == "DJI_20251214155700_0003"
    assert report["summary"]["set_count"] == 2
    assert report["summary"]["object_count"] == 7


def test_unsorted_intake_builds_one_timestamp_mini_set_from_folder_listing() -> None:
    """Per-set fanout should filter one Mini capture from a multi-set folder listing."""

    folder_prefix = "IHV_UPLOAD/_unsorted/Mini/2025-12-15/DCIM/DJI_001"
    relative_set_path = "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002"
    objects = [
        _s3_object(f"{folder_prefix}/DJI_20251214155315_0002_D.LRF", size=10),
        _s3_object(f"{folder_prefix}/DJI_20251214155315_0002_D.SRT", size=5),
        _s3_object(f"{folder_prefix}/DJI_20251214155700_0003_D.LRF", size=10),
        _s3_object(f"{folder_prefix}/DJI_20251214155700_0003_D.SRT", size=5),
    ]

    def fake_lister(
        bucket: str,
        prefix_arg: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert prefix_arg == folder_prefix
        assert endpoint_url is None
        return objects

    report = build_unsorted_media_intake_report_for_set(
        relative_set_path,
        UnsortedIntakeOptions(uri="s3://ihv-cenic/IHV_UPLOAD/_unsorted/"),
        object_lister=fake_lister,
    )

    assert [item["relative_set_path"] for item in report["sets"]] == [relative_set_path]
    assert report["summary"]["set_count"] == 1
    assert report["summary"]["object_count"] == 2
    assert [item["file_name"] for item in report["sets"][0]["files"]] == [
        "DJI_20251214155315_0002_D.LRF",
        "DJI_20251214155315_0002_D.SRT",
    ]


def test_unsorted_intake_ignores_macos_appledouble_objects() -> None:
    """Finder metadata sidecars should not appear as review records."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        assert bucket == "ihv-cenic"
        assert prefix == "IHV_UPLOAD/_unsorted"
        assert endpoint_url is None
        return [
            {
                "Key": "IHV_UPLOAD/_unsorted/M3M/set/file.JPG",
                "Size": 10,
                "LastModified": "2026-03-25T12:00:00+00:00",
                "ETag": '"file-etag"',
            },
            {
                "Key": "IHV_UPLOAD/_unsorted/M3M/set/._file.JPG",
                "Size": 82,
                "LastModified": "2026-03-25T12:00:01+00:00",
                "ETag": '"appledouble-etag"',
            },
        ]

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(uri="s3://ihv-cenic/IHV_UPLOAD/_unsorted/"),
        object_lister=fake_lister,
    )

    assert report["summary"]["object_count"] == 1
    assert report["sets"][0]["files"][0]["file_name"] == "file.JPG"


def test_cli_unsorted_intake_writes_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The unsorted-intake CLI writes a report and prints the summary."""

    output_path = tmp_path / "unsorted-intake.json"
    report = {
        "schema_version": 1,
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_unsorted"},
        "summary": {"object_count": 0, "set_count": 0},
        "sets": [],
    }

    seen_options: list[UnsortedIntakeOptions] = []

    def fake_report(options: UnsortedIntakeOptions) -> dict[str, object]:
        """Capture CLI options and return a small report."""

        seen_options.append(options)
        return report

    monkeypatch.setattr(
        "ingestion.commands.cli_unsorted_intake_commands._build_unsorted_media_intake_report",
        fake_report,
    )

    assert (
        ingestion_main(
            [
                "unsorted-intake",
                "--s3-uri",
                "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
                "--output",
                str(output_path),
                "--max-sets",
                "3",
                "--embedded-gps-sample-every",
                "4",
                "--extract-embedded-gps-with-sidecars",
                "--embedded-gps-cache-root",
                "s3://ihv-cenic/cache/embedded-gps",
                "--set-report-cache-root",
                "s3://ihv-cenic/cache/unsorted-set-reports",
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()
    assert seen_options[0].max_sets == 3
    assert seen_options[0].embedded_gps_sample_every == 4
    assert seen_options[0].skip_embedded_gps_when_sidecar_points is False
    assert seen_options[0].embedded_gps_cache_root == "s3://ihv-cenic/cache/embedded-gps"
    assert seen_options[0].set_report_cache_root == "s3://ihv-cenic/cache/unsorted-set-reports"
