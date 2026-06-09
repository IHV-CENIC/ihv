"""Tests for sorted-media metadata-report builders and CLI output."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from map.ingestion.cli import main as ingestion_main
from map.ingestion.dagster_defs import _sorted_media_metadata_preview
from map.ingestion.metadata_report import (
    MetadataReportOptions,
    build_sorted_media_metadata_report,
)


def test_build_sorted_media_metadata_report_links_sidecars() -> None:
    """Fresh reports include every file plus media/sidecar links and filename metadata."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        """Return one sorted media set containing media, sidecar, and multispectral files."""
        return [
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_D.SRT"
                ),
                "Size": 10,
                "LastModified": "2026-02-27T20:09:53+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/"
                    "DJI_20251003120455_0383_MS_NIR.TIF"
                ),
                "Size": 30,
                "LastModified": "2026-02-27T20:09:54+00:00",
                "ETag": '"etag-3"',
            },
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        """Return deterministic SRT content for metadata-report sidecar parsing."""
        assert key.endswith(".SRT")
        return "1\n00:00:00,000 --> 00:00:01,000\nGPS: 38.1,-122.1\n"

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(endpoint_url="https://s3-west.nrp-nautilus.io"),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
    )

    files = {item["file_name"]: item for item in report["files"]}
    assert report["summary"]["file_count"] == 3
    assert report["summary"]["by_role"] == {"media": 2, "sidecar": 1}
    assert files["DJI_20251003120455_0383_D.JPG"]["sidecar_keys"] == [
        "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/"
        "DJI_001/DJI_20251003120455_0383_D.SRT"
    ]
    assert files["DJI_20251003120455_0383_D.JPG"]["filename_metadata"] == {
        "camera_suffix": "D",
        "date_token": "20251003",
        "time_token": "120455",
    }
    assert (
        files["DJI_20251003120455_0383_MS_NIR.TIF"]["filename_metadata"]["multispectral_band"]
        == "NIR"
    )
    assert files["DJI_20251003120455_0383_D.SRT"]["paired_media_keys"] == [
        "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/"
        "DJI_001/DJI_20251003120455_0383_D.JPG"
    ]
    assert files["DJI_20251003120455_0383_D.SRT"]["sidecar_content_metadata"] == {
        "byte_count": 49,
        "first_timing": "00:00:00,000 --> 00:00:01,000",
        "last_timing": "00:00:00,000 --> 00:00:01,000",
        "line_count": 3,
        "parsed": True,
        "srt_timing_count": 1,
    }


def test_cli_metadata_report_writes_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The metadata-report CLI writes a JSON report and prints only the summary."""
    output_path = tmp_path / "metadata-report.json"
    report = {
        "schema_version": 1,
        "source": {"bucket": "ihv-cenic", "prefix": "IHV_UPLOAD/_sorted_data/BLOCKS"},
        "summary": {"file_count": 0, "total_size": 0},
        "files": [],
    }

    monkeypatch.setattr(
        "map.ingestion.cli.build_sorted_media_metadata_report",
        lambda _: report,
    )

    assert (
        ingestion_main([
            "metadata-report",
            "--s3-uri",
            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/",
            "--output",
            str(output_path),
            "--no-sidecar-content",
        ])
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()


def test_sorted_media_metadata_preview_is_readable() -> None:
    """Dagster metadata should expose a human-readable sorted-media preview."""

    preview = _sorted_media_metadata_preview({
        "source": {"uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/"},
        "summary": {
            "by_media_kind": {"image": 2, "video": 1},
            "by_role": {"media": 2, "sidecar": 1},
            "file_count": 3,
            "media_sidecar_link_count": 1,
            "total_size": 1536,
        },
        "files": [
            {
                "relative_path": "CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.JPG",
                "role": "media",
                "media_kind": "image",
                "sidecar_keys": [
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.SRT"
                ],
            },
            {
                "relative_path": "CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.SRT",
                "role": "sidecar",
                "media_kind": "sidecar",
                "paired_media_keys": [
                    "IHV_UPLOAD/_sorted_data/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.JPG"
                ],
            },
        ],
    })

    assert "Sorted media metadata report" in preview
    assert "Files: 3" in preview
    assert "1.5 KiB" in preview
    assert "media: 2" in preview
    assert "Sample files" in preview
