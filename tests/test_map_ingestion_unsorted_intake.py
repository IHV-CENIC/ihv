"""Tests for the unsorted-intake map-ingestion helpers and CLI path."""

from __future__ import annotations

import json
from pathlib import Path

import map.ingestion.unsorted_intake_metadata as unsorted_intake_metadata_module
import map.ingestion.unsorted_intake_sets as unsorted_intake_sets_module
import pytest
from map.ingestion.cli import main as ingestion_main
from map.ingestion.dagster_previews import (
    unsorted_media_intake_preview as _unsorted_media_intake_preview,
)
from map.ingestion.unsorted_intake import UnsortedIntakeOptions


def test_group_path_collapses_i360_video_into_capture_key() -> None:
    """Group raw I360 video objects by their capture token rather than filename."""

    group = unsorted_intake_sets_module.group_path(
        "I360/DCIM/Camera01/VID_20260107_120100_00_022.insv"
    )

    assert group == "I360/DCIM/Camera01/20260107_120100_022"


def test_group_path_collapses_drone_dcim_files_to_camera_folder() -> None:
    """Group DJI DCIM files by camera folder instead of one set per file."""

    group = unsorted_intake_sets_module.group_path(
        "Mini/2025-12-15/DCIM/DJI_001/DJI_20251214155315_0002_D.LRF"
    )

    assert group == "Mini/2025-12-15/DCIM/DJI_001"


def test_unsorted_metadata_classification_keeps_unsorted_only_extensions() -> None:
    """Unsorted intake keeps its extra video and sidecar extensions after helper reuse."""

    assert unsorted_intake_metadata_module.file_role(".lrf") == "media"
    assert unsorted_intake_metadata_module.media_kind(".lrf") == "video"
    assert unsorted_intake_metadata_module.file_role(".lrv") == "sidecar"
    assert unsorted_intake_metadata_module.media_kind(".lrv") == "sidecar"
    assert unsorted_intake_metadata_module.file_role(".scr") == "sidecar"
    assert unsorted_intake_metadata_module.file_role(".thm") == "sidecar"


@pytest.mark.parametrize(
    ("source", "extension", "expected_asset_class", "expected_confidence", "expected_reasons"),
    [
        ("i360", ".mp4", "i360_row_video", "high", []),
        ("mini", ".lrf", "drone_rgb_video", "medium", []),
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


def test_build_sorting_candidate_uses_review_segments_when_block_or_date_missing() -> None:
    """Use review path segments and explicit reasons when routing metadata is incomplete."""

    candidate = unsorted_intake_sets_module.build_sorting_candidate(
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

    monkeypatch.setattr("map.ingestion.cli.build_unsorted_media_intake_report", fake_report)

    assert (
        ingestion_main([
            "unsorted-intake",
            "--s3-uri",
            "s3://ihv-cenic/IHV_UPLOAD/_unsorted/",
            "--output",
            str(output_path),
            "--max-sets",
            "3",
        ])
        == 0
    )

    response = json.loads(capsys.readouterr().out)
    assert response["output"] == str(output_path)
    assert output_path.exists()
    assert seen_options[0].max_sets == 3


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
                    "destination_prefix": (
                        "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-03-25/"
                        "m3m/DJI_202603251450_001/"
                    ),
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
