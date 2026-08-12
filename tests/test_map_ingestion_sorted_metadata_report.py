"""Tests for sorted-media metadata-report builders and CLI output."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from map.ingestion import (
    metadata_report,
    sorted_metadata_report_builder,
    sorted_metadata_report_fanout,
)
from map.ingestion import (
    sorted_metadata_report_adaptation,
    sorted_metadata_report_assembly,
)
from map.ingestion.cli import main as ingestion_main
from map.ingestion.dagster_media_report_previews import sorted_media_metadata_preview
from map.ingestion.metadata_report import (
    build_sorted_media_metadata_report,
)
from map.ingestion.metadata_report_options import MetadataReportOptions
from map.ingestion.s3_text_objects import load_s3_text_object


def test_metadata_report_owners_expose_only_direct_operations() -> None:
    """Full, fan-out, and builder owners should not re-export one another's operations."""

    for name in (
        "EmbeddedGpsLoader",
        "MetadataReportOptions",
        "S3ObjectLister",
        "S3MediaObject",
        "build_set_records",
        "cached_sorted_set_metadata_report",
        "metadata_report_files",
        "write_json",
        "write_sorted_media_metadata_report",
    ):
        assert name not in metadata_report.__dict__
    fanout_names = {
        "build_sorted_media_metadata_report_for_set",
        "discover_sorted_media_metadata_sets",
        "merge_sorted_media_metadata_reports",
    }
    assert metadata_report.__all__ == ["build_sorted_media_metadata_report"]
    assert fanout_names.isdisjoint(metadata_report.__dict__)
    assert set(sorted_metadata_report_fanout.__all__) == fanout_names
    assert "build_sorted_media_metadata_report" not in sorted_metadata_report_fanout.__dict__
    assert sorted_metadata_report_builder.__all__ == [
        "build_sorted_metadata_report_from_objects"
    ]
    assert "build_sorted_metadata_report_from_objects" not in metadata_report.__dict__
    assert "build_sorted_metadata_report_from_objects" not in (
        sorted_metadata_report_fanout.__dict__
    )


def test_metadata_report_options_exposes_only_the_configuration_contract() -> None:
    """Consumers should import the sorted-report options from its direct owner."""

    from map.ingestion import metadata_report_options

    for name in ("DEFAULT_SORTED_MEDIA_URI", "dataclass"):
        assert name not in metadata_report_options.__dict__
    assert set(metadata_report_options.__all__) == {"MetadataReportOptions"}


def test_sorted_metadata_report_owners_are_direct_and_bounded() -> None:
    """Assembly and adaptation are separate direct owners with no mixed facade."""

    assert importlib.util.find_spec("map.ingestion.sorted_metadata_report_records") is None
    assert sorted_metadata_report_assembly.__all__ == ["build_sorted_set_records"]
    assert sorted_metadata_report_adaptation.__all__ == [
        "adapt_sorted_set_record_for_validation"
    ]
    for module in (
        sorted_metadata_report_assembly,
        sorted_metadata_report_adaptation,
    ):
        for name in (
            "MetadataReportOptions",
            "build_set_records",
            "cached_unsorted_embedded_gps_metadata",
            "metadata_report_files",
            "write_json",
        ):
            assert name not in module.__dict__


def test_load_s3_text_object_uses_configured_aws_cli(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow sidecar text loading to use the same AWS CLI path as inventory scans."""

    commands: list[list[str]] = []
    monkeypatch.setenv("MAP_AWS_CLI", "/dagster-home/venv/bin/aws")

    class FakeProc:
        returncode = 0
        stdout = b"sidecar text"

    def fake_run(command: list[str], **kwargs: object) -> FakeProc:
        commands.append(command)
        assert kwargs["check"] is False
        assert kwargs["capture_output"] is True
        return FakeProc()

    monkeypatch.setattr("map.ingestion.s3_text_objects.subprocess.run", fake_run)

    assert (
        load_s3_text_object(
            "ihv-cenic",
            "IHV_UPLOAD/_unsorted/set/file.MRK",
            "https://s3-west.nrp-nautilus.io",
            64_000,
        )
        == "sidecar text"
    )
    assert commands == [
        [
            "/dagster-home/venv/bin/aws",
            "--endpoint-url",
            "https://s3-west.nrp-nautilus.io",
            "s3",
            "cp",
            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/set/file.MRK",
            "-",
        ]
    ]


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
                    "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-02-27T20:09:52+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.SRT"
                ),
                "Size": 10,
                "LastModified": "2026-02-27T20:09:53+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/"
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
    assert report["summary"]["set_validation"] == {
        "by_finding_category": {},
        "by_priority": {},
        "ready_set_count": 1,
        "review_needed_set_count": 0,
        "set_count": 1,
    }
    assert report["set_validation"]["sets"][0]["status"] == "ready"
    assert report["set_validation"]["sets"][0]["asset_class"] == "drone_multispectral"
    assert files["DJI_20251003120455_0383_D.JPG"]["sidecar_keys"] == [
        "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.SRT"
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
        "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.JPG"
    ]
    assert files["DJI_20251003120455_0383_D.SRT"]["sidecar_content_metadata"] == {
        "byte_count": 49,
        "first_timing": "00:00:00,000 --> 00:00:01,000",
        "last_timing": "00:00:00,000 --> 00:00:01,000",
        "line_count": 3,
        "parsed": True,
        "srt_timing_count": 1,
    }


def test_sorted_report_uses_current_unsorted_i360_lrv_pairing() -> None:
    """Sorted reports should use the current intake handling for Insta360 LRV proxies."""

    prefix = "IHV/SORTED/BLOCKS/H4/2026-01-07/i360"
    media_key = f"{prefix}/VID_20260107_120100_00_022.insv"
    lrv_key = f"{prefix}/LRV_20260107_120100_01_022.lrv"

    def fake_lister(
        bucket: str,
        list_prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": media_key, "Size": 30, "ETag": '"etag-media"'},
            {"Key": lrv_key, "Size": 10, "ETag": '"etag-lrv"'},
        ]

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(parse_embedded_gps_content=False),
        object_lister=fake_lister,
    )

    files = {item["file_name"]: item for item in report["files"]}
    assert report["set_validation"]["sets"][0]["extracted_metadata"]["source"] == "i360"
    assert files["LRV_20260107_120100_01_022.lrv"]["sidecar_role"] == ("insta360_lrv_proxy")
    assert files["LRV_20260107_120100_01_022.lrv"]["sidecar_for_key"] == media_key
    assert files["VID_20260107_120100_00_022.insv"]["sidecar_keys"] == [lrv_key]


def test_build_sorted_media_metadata_report_records_extractor_outputs(
    tmp_path: Path,
) -> None:
    """Opt-in sorted reports persist bounded extractor outputs for local files."""

    tif_key = (
        "IHV/SORTED/BLOCKS/CREEK/2026-01-01/m3m/DJI_001/DJI_20260101120000_0001_MS_NIR.TIF"
    )
    video_key = (
        "IHV/SORTED/BLOCKS/CREEK/2026-01-01/i360/VID_001/VID_20260101_120000_00_001.mp4"
    )
    for key in (tif_key, video_key):
        local_path = tmp_path / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text("fixture", encoding="utf-8")

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": tif_key, "Size": 30, "ETag": '"etag-tif"'},
            {"Key": video_key, "Size": 40, "ETag": '"etag-video"'},
        ]

    def fake_runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        payloads = {
            "exiftool": [{"SourceFile": command[-1], "Make": "fixture"}],
            "ffprobe": {"streams": [{"codec_type": "video"}]},
            "gdalinfo": {"driverShortName": "GTiff"},
        }
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(payloads[command[0]]),
            stderr="",
        )

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            record_extractor_outputs=True,
            extractor_local_root=str(tmp_path),
            parse_sidecar_content=False,
        ),
        object_lister=fake_lister,
        extractor_runner=fake_runner,
        rasterio_reader=lambda path: {"crs": "EPSG:4326", "name": path.name},
    )

    files = {item["file_name"]: item for item in report["files"]}
    assert [
        item["tool"]
        for item in files["DJI_20260101120000_0001_MS_NIR.TIF"]["extractor_outputs"]
    ] == ["exiftool", "gdalinfo", "rasterio"]
    assert [
        item["tool"] for item in files["VID_20260101_120000_00_001.mp4"]["extractor_outputs"]
    ] == ["exiftool", "ffprobe"]
    assert report["summary"]["extractor_outputs"] == {
        "by_status": {"succeeded": 5},
        "by_tool": {
            "exiftool": {"succeeded": 2},
            "ffprobe": {"succeeded": 1},
            "gdalinfo": {"succeeded": 1},
            "rasterio": {"succeeded": 1},
        },
        "output_count": 5,
    }


def test_sorted_metadata_extractor_mode_excludes_derivatives_and_limits_media() -> None:
    """Selected extraction runs should not reprocess ODM outputs or every source frame."""

    prefix = "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_001"
    raw_one = f"{prefix}/DJI_20260108120000_0001_MS_NIR.TIF"
    raw_two = f"{prefix}/DJI_20260108120001_0002_MS_NIR.TIF"
    sidecar = f"{prefix}/DJI_20260108120000_0001_MS_NIR.MRK"
    derivative = f"{prefix}/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"

    def fake_lister(
        bucket: str,
        list_prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        return [
            {"Key": raw_one, "Size": 10, "ETag": '"raw-one"'},
            {"Key": raw_two, "Size": 11, "ETag": '"raw-two"'},
            {"Key": sidecar, "Size": 12, "ETag": '"sidecar"'},
            {"Key": derivative, "Size": 13, "ETag": '"derived"'},
        ]

    report = build_sorted_media_metadata_report(
        MetadataReportOptions(
            exclude_derivative_outputs=True,
            max_extractor_media_files=1,
            parse_sidecar_content=False,
        ),
        object_lister=fake_lister,
    )

    assert {item["key"] for item in report["files"]} == {raw_one, sidecar}


def test_cli_metadata_report_writes_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The metadata-report CLI writes a JSON report and prints only the summary."""
    output_path = tmp_path / "metadata-report.json"
    report = {
        "schema_version": 1,
        "source": {"bucket": "ihv-cenic", "prefix": "IHV/SORTED/BLOCKS"},
        "summary": {"file_count": 0, "total_size": 0},
        "files": [],
    }

    monkeypatch.setattr(
        "map.ingestion.cli_sorted_media_commands._build_sorted_media_metadata_report",
        lambda _: report,
    )

    assert (
        ingestion_main(
            [
                "metadata-report",
                "--s3-uri",
                "s3://ihv-cenic/IHV/SORTED/BLOCKS/",
                "--output",
                str(output_path),
                "--no-sidecar-content",
            ]
        )
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()


def test_sorted_media_metadata_preview_is_readable() -> None:
    """Dagster metadata should expose a human-readable sorted-media preview."""

    preview = sorted_media_metadata_preview(
        {
            "source": {"uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/"},
            "summary": {
                "by_media_kind": {"image": 2, "video": 1},
                "by_role": {"media": 2, "sidecar": 1},
                "file_count": 3,
                "media_sidecar_link_count": 1,
                "set_validation": {
                    "by_finding_category": {"classification": 1},
                    "ready_set_count": 1,
                    "review_needed_set_count": 1,
                    "set_count": 2,
                },
                "total_size": 1536,
            },
            "files": [
                {
                    "relative_path": (
                        "CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.JPG"
                    ),
                    "role": "media",
                    "media_kind": "image",
                    "sidecar_keys": [
                        "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.SRT"
                    ],
                },
                {
                    "relative_path": (
                        "CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.SRT"
                    ),
                    "role": "sidecar",
                    "media_kind": "sidecar",
                    "paired_media_keys": [
                        "IHV/SORTED/BLOCKS/CREEK/2025-10-03/m3m/DJI_001/DJI_20251003120455_0383_D.JPG"
                    ],
                },
            ],
        }
    )

    assert "Sorted media metadata report" in preview
    assert "Files: 3" in preview
    assert "1.5 KiB" in preview
    assert "media: 2" in preview
    assert "Set validation" in preview
    assert "Needs review: 1" in preview
    assert "classification: 1" in preview
    assert "Sample files" in preview
