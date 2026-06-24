"""File metadata, sidecar loading, and classification helpers for unsorted intake."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.classifier import classify_media_signals
from map.ingestion.extractor_outputs import (
    ExtractorOutputConfig,
    extraction_requirements,
    extractor_output_summary,
)
from map.ingestion.metadata_report_files import (
    TEXT_SIDECAR_EXTENSIONS,
    SidecarLoader,
    file_role as base_file_role,
    media_kind as base_media_kind,
    scanned_file_record,
)
from map.ingestion.unsorted_intake_sidecar_gps import (
    GPS_SIDECAR_EXTENSIONS,
    build_sidecar_gps_summary,
    parse_sidecar_altitudes_text,
    parse_sidecar_gps_points_text,
)
from map.ingestion.s3_scanner import SortedMediaObject


UNSORTED_MEDIA_EXTENSIONS = frozenset({".lrf"})
UNSORTED_SIDECAR_EXTENSIONS = frozenset({".lrv", ".scr", ".thm"})
MAX_SERIALIZED_GPS_POINTS = 500


def file_record(
    bucket: str,
    item: SortedMediaObject,
    *,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
    extractor_output_config: ExtractorOutputConfig | None = None,
) -> dict[str, Any]:
    """Build the serialized report entry for one unsorted S3 object."""
    extension = Path(item.relative_path).suffix.lower()
    role = file_role(extension)
    requirements = _extraction_requirements(extension, role)
    record = scanned_file_record(
        bucket,
        item,
        extension=extension,
        role=role,
        media_kind_name=media_kind(extension),
        requirements=requirements,
        extractor_output_config=extractor_output_config,
    )
    if role == "sidecar" and extension in GPS_SIDECAR_EXTENSIONS:
        record["sidecar_gps_metadata"] = sidecar_gps_metadata(
            bucket,
            item.key,
            extension,
            endpoint_url,
            max_sidecar_bytes,
            parse_sidecar_content,
            sidecar_loader,
        )
    return record


def required_tools(files: Sequence[Mapping[str, Any]]) -> list[str]:
    """Collect the distinct extractor tool names referenced by file records."""
    return sorted(
        {
            str(requirement["tool"])
            for item in files
            for requirement in item.get("extraction_requirements", [])
        }
    )


def required_extractor_packages(files: Sequence[Mapping[str, Any]]) -> list[str]:
    """Collect non-Python package names required by planned extractors."""
    return sorted(
        {
            str(requirement["package"])
            for item in files
            for requirement in item.get("extraction_requirements", [])
            if requirement.get("package") != "python"
        }
    )


def extractor_outputs_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate recorded extractor outputs across one grouped media set."""

    return extractor_output_summary(files)


def classification(source: str, files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Classify an unsorted media set from source hints and file extensions."""
    result = classify_media_signals(
        source=source,
        joined_names=" ".join(str(item["file_name"]).lower() for item in files),
        suffixes={str(item["extension"]) for item in files},
        i360_sources={"i360"},
        known_rgb_sources={"m3m", "mini"},
        unknown_reason="could not classify unsorted media set from source or file extensions",
    )
    return {
        "asset_class": result.asset_class,
        "modality": result.modality,
        "confidence": result.confidence,
        "reasons": list(result.reasons),
    }


def date_from_filename_metadata(metadata: Mapping[str, Any]) -> str | None:
    """Convert a filename metadata date token into ``YYYY-MM-DD`` format."""
    token = metadata.get("date_token")
    if token is None:
        return None
    text = str(token)
    return f"{text[:4]}-{text[4:6]}-{text[6:8]}"


def _extraction_requirements(extension: str, role: str) -> list[dict[str, str]]:
    """List the planned metadata extraction steps needed for a file type."""
    return extraction_requirements(extension, role)


def sidecar_gps_metadata(
    bucket: str,
    key: str,
    extension: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    """Load and summarize GPS hints from a supported text sidecar object."""
    if not parse_sidecar_content:
        return {
            "parsed": False,
            "reason": "sidecar content parsing disabled",
            "point_count": 0,
        }
    if extension not in TEXT_SIDECAR_EXTENSIONS and extension not in GPS_SIDECAR_EXTENSIONS:
        return {
            "parsed": False,
            "reason": "unsupported sidecar text extension",
            "point_count": 0,
        }
    text = sidecar_loader(bucket, key, endpoint_url, max_sidecar_bytes)
    if text is None:
        return {
            "parsed": False,
            "reason": "not loaded or exceeded max_sidecar_bytes",
            "point_count": 0,
        }
    points = parse_sidecar_gps_points_text(text, extension)
    altitudes = parse_sidecar_altitudes_text(text, extension)
    metadata = build_sidecar_gps_summary(
        points,
        parsed=True,
        reason=None,
        altitudes=altitudes,
    )
    if points:
        metadata["points"] = [
            list(point) for point in _sample_gps_points(points, MAX_SERIALIZED_GPS_POINTS)
        ]
    return metadata


def _sample_gps_points(
    points: Sequence[tuple[float, float]],
    max_points: int,
) -> list[tuple[float, float]]:
    """Return a bounded, evenly spaced sample of parsed GPS points."""

    if len(points) <= max_points:
        return list(points)
    if max_points <= 1:
        return [points[0]]
    last_index = len(points) - 1
    return [
        points[round(index * last_index / (max_points - 1))] for index in range(max_points)
    ]


def file_role(extension: str) -> str:
    """Classify an extension as media, sidecar, or other."""
    if extension.lower() == ".lrv":
        return "sidecar"
    return base_file_role(
        extension,
        extra_media_extensions=UNSORTED_MEDIA_EXTENSIONS,
        extra_sidecar_extensions=UNSORTED_SIDECAR_EXTENSIONS,
    )


def media_kind(extension: str) -> str:
    """Map an extension to the broad media kind used in the intake report."""
    if extension.lower() == ".lrv":
        return "sidecar"
    return base_media_kind(
        extension,
        extra_video_extensions=UNSORTED_MEDIA_EXTENSIONS,
    )
