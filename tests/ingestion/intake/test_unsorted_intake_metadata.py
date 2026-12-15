"""Tests for unsorted-intake file roles and source-based classification."""

from __future__ import annotations

import pytest

from ingestion.contracts import metadata_file_contracts
from ingestion.media import metadata_report_files
from ingestion.media.extractor.requirements import extraction_requirements
from ingestion.contracts.metadata_file_contracts import is_primary_media_file
from ingestion.intake.unsorted_intake_metadata import classification, file_role, media_kind


def test_metadata_file_contracts_are_separate_from_report_payload_construction() -> None:
    """File role and loader contracts should not be exported by the record builder."""

    moved_names = {
        "MEDIA_EXTENSIONS",
        "SIDECAR_EXTENSIONS",
        "TEXT_SIDECAR_EXTENSIONS",
        "SidecarLoader",
        "extension",
        "file_role",
        "media_kind",
    }
    assert set(metadata_file_contracts.__all__) == moved_names | {
        "I360_EXTENSIONS",
        "IMAGE_EXTENSIONS",
        "PRIMARY_MEDIA_KINDS",
        "RASTER_EXTENSIONS",
        "VIDEO_EXTENSIONS",
        "is_primary_media_file",
    }
    assert moved_names.isdisjoint(metadata_report_files.__dict__)
    assert set(metadata_report_files.__all__) == {
        "media_for_sidecar",
        "scanned_file_record",
        "sidecar_content_metadata",
        "sidecars_for_media",
    }
    for name in ("Any", "ExtractorOutputConfig", "Mapping", "Path", "Sequence"):
        assert name not in metadata_report_files.__dict__
    for name in ("Callable", "Collection", "Path"):
        assert name not in metadata_file_contracts.__dict__


@pytest.mark.parametrize(
    ("suffix", "media_tools", "sidecar_tools"),
    [
        (".jpg", ["exiftool"], ["exiftool"]),
        (".arw", ["exiftool"], ["exiftool"]),
        (".insv", ["exiftool", "ffprobe"], []),
        (".lrv", [], []),
        (".lrf", ["exiftool", "ffprobe"], []),
        (".mp4", ["exiftool", "ffprobe"], []),
        (".tif", ["exiftool", "gdalinfo", "rasterio"], ["exiftool", "gdalinfo", "rasterio"]),
        (".ply", [], []),
    ],
)
def test_extractor_plan_follows_the_capture_kinds(
    suffix: str, media_tools: list[str], sidecar_tools: list[str]
) -> None:
    """The plan reads images, rasters, and full videos, and skips the Insta360 `.lrv` proxy."""

    assert [item["tool"] for item in extraction_requirements(suffix, "media")] == media_tools
    assert [
        item["tool"] for item in extraction_requirements(suffix, "sidecar")
    ] == sidecar_tools


def test_primary_media_files_exclude_sidecars_and_nonvisual_kinds() -> None:
    """Capture-count and capture-window logic must ignore sidecars and metadata files."""

    assert is_primary_media_file({"role": "media", "media_kind": "image"})
    assert is_primary_media_file({"role": "media", "media_kind": "raster"})
    assert is_primary_media_file({"media_kind": "video"})
    assert not is_primary_media_file({"role": "sidecar", "media_kind": "video"})
    assert not is_primary_media_file({"role": "media", "media_kind": "point_cloud"})
    assert not is_primary_media_file({"role": "media", "media_kind": "metadata"})
    assert not is_primary_media_file({})


def test_unsorted_metadata_classification_keeps_unsorted_only_extensions() -> None:
    """Unsorted intake keeps its extra video and sidecar extensions after helper reuse."""

    assert file_role(".lrf") == "media"
    assert media_kind(".lrf") == "video"
    assert file_role(".lrv") == "sidecar"
    assert media_kind(".lrv") == "sidecar"
    assert file_role(".scr") == "sidecar"
    assert file_role(".thm") == "sidecar"
    assert file_role(".xmp") == "sidecar"
    assert file_role(".heic") == "media"
    assert media_kind(".heic") == "image"
    assert file_role(".arw") == "media"
    assert media_kind(".arw") == "image"
    assert file_role(".hif") == "media"
    assert media_kind(".hif") == "image"
    assert [item["tool"] for item in extraction_requirements(".arw", "media")] == ["exiftool"]
    assert [item["tool"] for item in extraction_requirements(".hif", "media")] == ["exiftool"]


@pytest.mark.parametrize(
    ("source", "extension", "expected_asset_class", "expected_confidence", "expected_reasons"),
    [
        ("i360", ".mp4", "i360_row_video", "high", []),
        ("mini", ".lrf", "drone_rgb_video", "medium", []),
        ("mini", ".mp4", "drone_rgb_video", "medium", []),
        ("a7cr", ".arw", "drone_rgb_image", "medium", []),
        ("a7cr", ".hif", "drone_rgb_image", "medium", []),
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

    result = classification(
        source,
        [{"extension": extension, "file_name": f"sample{extension.upper()}"}],
    )

    assert result["asset_class"] == expected_asset_class
    assert result["confidence"] == expected_confidence
    assert result["reasons"] == expected_reasons


def test_unsorted_metadata_classifies_iphone_video_still_and_timelapse() -> None:
    """iPhone media stays known RGB media while time-lapse gets its own modality."""

    video = classification(
        "iphone",
        [{"extension": ".mov", "file_name": "IMG_1475.MOV"}],
    )
    still = classification(
        "iphone",
        [{"extension": ".heic", "file_name": "IMG_1476.HEIC"}],
    )
    timelapse = classification(
        "iphone",
        [{"extension": ".mov", "file_name": "Time-Lapse/IMG_1477.MOV"}],
    )

    assert (video["asset_class"], video["modality"], video["confidence"]) == (
        "drone_rgb_video",
        "video",
        "medium",
    )
    assert (still["asset_class"], still["modality"], still["confidence"]) == (
        "drone_rgb_image",
        "rgb",
        "medium",
    )
    assert (timelapse["asset_class"], timelapse["modality"], timelapse["confidence"]) == (
        "drone_rgb_video",
        "timelapse",
        "medium",
    )
