"""Tests for the unsorted-intake map-ingestion helpers and CLI path."""

from __future__ import annotations

import json
from pathlib import Path

import map.ingestion.unsorted_intake_metadata as unsorted_intake_metadata_module
import pytest
from map.ingestion import unsorted_intake as unsorted_intake_module
from map.ingestion.cli import main as ingestion_main
from map.ingestion.dagster_defs import _unsorted_media_intake_preview
from map.ingestion.unsorted_intake import (
    UnsortedIntakeOptions,
    build_unsorted_media_intake_report,
    parse_sidecar_gps_points_text,
)


def test_build_unsorted_media_intake_report_creates_sorting_candidates() -> None:
    """Unsorted intake groups uploads and proposes canonical sorted destinations."""

    def fake_lister(
        bucket: str,
        prefix: str,
        endpoint_url: str | None,
    ) -> list[dict[str, object]]:
        """Return unsorted uploads spanning one drone set and one I360 video."""
        assert bucket == "ihv-cenic"
        assert prefix == "IHV_UPLOAD/_unsorted"
        return [
            {
                "Key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_MS_NIR.TIF"
                ),
                "Size": 30,
                "LastModified": "2026-03-26T02:04:46+00:00",
                "ETag": '"etag-1"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_D.JPG"
                ),
                "Size": 20,
                "LastModified": "2026-03-26T02:04:45+00:00",
                "ETag": '"etag-2"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_F_point0.SRT"
                ),
                "Size": 10,
                "LastModified": "2026-03-26T02:01:12+00:00",
                "ETag": '"etag-3"',
            },
            {
                "Key": (
                    "IHV_UPLOAD/_unsorted/I360/DCIM/Camera01/VID_20260107_120100_00_022.insv"
                ),
                "Size": 40,
                "LastModified": "2026-02-28T02:27:55+00:00",
                "ETag": '"etag-4"',
            },
        ]

    def fake_sidecar_loader(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_bytes: int,
    ) -> str:
        """Return one GPS-bearing sidecar payload for the unsorted intake report path."""
        assert bucket == "ihv-cenic"
        assert key.endswith(".SRT")
        assert endpoint_url == "https://s3-west.nrp-nautilus.io"
        assert max_bytes == 64_000
        return "1\n00:00:00,000 --> 00:00:00,033\n[latitude: 38.5001] [longitude: -122.4001]\n"

    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(
            endpoint_url="https://s3-west.nrp-nautilus.io",
            parse_sidecar_content=True,
        ),
        object_lister=fake_lister,
        sidecar_loader=fake_sidecar_loader,
    )

    assert report["summary"] == {
        "by_asset_class": {"drone_multispectral": 1, "i360_row_video": 1},
        "by_sorting_status": {"needs_review": 2},
        "object_count": 4,
        "set_count": 2,
        "total_size": 100,
    }
    m3m_set = report["sets"][1]
    assert m3m_set["relative_set_path"] == "M3M/DJI_202603251450_001"
    assert m3m_set["classification"]["asset_class"] == "drone_multispectral"
    assert m3m_set["extracted_metadata"]["capture_date"] == "2026-03-25"
    assert m3m_set["extracted_metadata"]["capture_date_source"] == "filename"
    assert m3m_set["extracted_metadata"]["multispectral_bands"] == ["NIR"]
    assert m3m_set["extracted_metadata"]["required_extractor_packages"] == [
        "exiftool",
        "gdal",
        "rasterio",
    ]
    assert m3m_set["extracted_metadata"]["required_tools"] == [
        "exiftool",
        "gdalinfo",
        "rasterio",
        "sidecar_parser",
    ]
    assert m3m_set["extracted_metadata"]["sidecar_gps_summary"] == {
        "first_point": [-122.4001, 38.5001],
        "last_point": [-122.4001, 38.5001],
        "parsed_sidecar_file_count": 1,
        "point_count": 1,
        "sidecar_file_count": 1,
    }
    tif_file = next(item for item in m3m_set["files"] if item["extension"] == ".tif")
    jpg_file = next(item for item in m3m_set["files"] if item["extension"] == ".jpg")
    srt_file = next(item for item in m3m_set["files"] if item["extension"] == ".srt")
    assert [item["tool"] for item in tif_file["extraction_requirements"]] == [
        "exiftool",
        "gdalinfo",
        "rasterio",
    ]
    assert [item["tool"] for item in jpg_file["extraction_requirements"]] == ["exiftool"]
    assert srt_file["sidecar_gps_metadata"]["point_count"] == 1
    assert m3m_set["sorting_candidate"]["destination_prefix"] == (
        "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-03-25/m3m/DJI_202603251450_001/"
    )
    assert (
        "block assignment requires GPS/GIS classification"
        in m3m_set["sorting_candidate"]["reasons"]
    )


def test_group_path_collapses_i360_video_into_capture_key() -> None:
    """Group raw I360 video objects by their capture token rather than filename."""

    group = unsorted_intake_module._group_path(
        "I360/DCIM/Camera01/VID_20260107_120100_00_022.insv"
    )

    assert group == "I360/DCIM/Camera01/20260107_120100_022"


def test_unsorted_metadata_classification_keeps_unsorted_only_extensions() -> None:
    """Unsorted intake keeps its extra video and sidecar extensions after helper reuse."""

    assert unsorted_intake_metadata_module._file_role(".lrf") == "media"
    assert unsorted_intake_metadata_module._media_kind(".lrf") == "video"
    assert unsorted_intake_metadata_module._file_role(".scr") == "sidecar"
    assert unsorted_intake_metadata_module._file_role(".thm") == "sidecar"


@pytest.mark.parametrize(
    ("source", "extension", "expected_asset_class", "expected_confidence", "expected_reasons"),
    [
        ("mini", ".mp4", "drone_rgb_video", "medium", []),
        (
            "office",
            ".jpg",
            "drone_rgb_image",
            "needs_review",
            ["image source could not be confidently assigned"],
        ),
    ],
)
def test_unsorted_metadata_classification_preserves_rgb_source_confidence_policy(
    source: str,
    extension: str,
    expected_asset_class: str,
    expected_confidence: str,
    expected_reasons: list[str],
) -> None:
    """Unsorted classification keeps its source-based RGB confidence rules."""

    result = unsorted_intake_metadata_module.classification(
        source,
        [{"extension": extension, "file_name": f"sample{extension.upper()}"}],
    )

    assert result["asset_class"] == expected_asset_class
    assert result["confidence"] == expected_confidence
    assert result["reasons"] == expected_reasons


def test_sorting_candidate_uses_review_segments_when_block_or_date_missing() -> None:
    """Use review path segments and explicit reasons when routing metadata is incomplete."""

    candidate = unsorted_intake_module._sorting_candidate(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS",
        block_id=None,
        capture_date=None,
        source="m3m",
        set_name="DJI_202603251450_001",
        classification={"confidence": "needs_review", "reasons": ["classification pending"]},
    )

    assert candidate == {
        "status": "needs_review",
        "destination_prefix": (
            "IHV_UPLOAD/_sorted_data/BLOCKS/_review/_unknown_date/m3m/DJI_202603251450_001/"
        ),
        "destination_uri": (
            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/_unknown_date/"
            "m3m/DJI_202603251450_001/"
        ),
        "block_id": None,
        "capture_date": None,
        "source": "m3m",
        "set_name": "DJI_202603251450_001",
        "reasons": [
            "classification pending",
            "block assignment requires GPS/GIS classification",
            "capture date requires metadata extraction or review",
        ],
    }


def test_parse_sidecar_gps_points_text_supports_srt_csv_and_gpx() -> None:
    """Sidecar parsing extracts GPS points from common field metadata formats."""

    assert parse_sidecar_gps_points_text(
        "[latitude: 38.5001] [longitude: -122.4001]",
        ".srt",
    ) == [(-122.4001, 38.5001)]
    assert parse_sidecar_gps_points_text(
        "time,latitude,longitude\n0,38.5,-122.4\n",
        ".csv",
    ) == [(-122.4, 38.5)]
    assert parse_sidecar_gps_points_text(
        '<gpx><trk><trkseg><trkpt lat="38.51" lon="-122.41" /></trkseg></trk></gpx>',
        ".gpx",
    ) == [(-122.41, 38.51)]
    assert (
        parse_sidecar_gps_points_text(
            "time,lat,lon\n0,38.5,-122.4\n",
            ".csv",
        )
        == []
    )
    assert (
        parse_sidecar_gps_points_text(
            "[lat: 38.5001] [lon: -122.4001]",
            ".srt",
        )
        == []
    )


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

    monkeypatch.setattr(
        "map.ingestion.cli.build_unsorted_media_intake_report",
        lambda _: report,
    )

    assert (
        ingestion_main([
            "unsorted-intake",
            "--s3-uri",
            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
            "--output",
            str(output_path),
        ])
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()


def test_unsorted_media_intake_preview_is_readable() -> None:
    """Dagster metadata should expose a human-readable unsorted-intake preview."""

    preview = _unsorted_media_intake_preview({
        "source": {"uri": "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"},
        "summary": {
            "by_asset_class": {"drone_multispectral": 1},
            "by_sorting_status": {"needs_review": 1},
            "object_count": 2,
            "set_count": 1,
            "total_size": 1536,
        },
        "sets": [
            {
                "relative_set_path": "M3M/DJI_202603251450_001",
                "classification": {"asset_class": "drone_multispectral"},
                "sorting_candidate": {
                    "destination_prefix": "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-03-25/m3m/DJI_202603251450_001/",
                    "reasons": ["block assignment requires GPS/GIS classification"],
                    "status": "needs_review",
                },
            }
        ],
    })

    assert "Unsorted media intake report" in preview
    assert "Objects: 2" in preview
    assert "1.5 KiB" in preview
    assert "drone_multispectral" in preview
    assert "M3M/DJI_202603251450_001" in preview
