"""File metadata, sidecar loading, and classification helpers for unsorted intake."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.classifier import classify_media_signals
from map.ingestion.embedded_gps import (
    EmbeddedGpsLoader,
    embedded_gps_summary as build_embedded_gps_summary,
    media_supports_embedded_gps,
)
from map.ingestion.metadata_report_files import (
    TEXT_SIDECAR_EXTENSIONS,
    SidecarLoader,
    file_role as shared_file_role,
    filename_metadata,
    media_kind as shared_media_kind,
)
from map.ingestion.unsorted_intake_sidecar_gps import (
    GPS_SIDECAR_EXTENSIONS,
    build_sidecar_gps_summary,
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
) -> dict[str, Any]:
    """Build the serialized report entry for one unsorted S3 object."""
    extension = Path(item.relative_path).suffix.lower()
    role = file_role(extension)
    record = {
        "key": item.key,
        "uri": f"s3://{bucket}/{item.key}",
        "relative_path": item.relative_path,
        "file_name": Path(item.relative_path).name,
        "extension": extension,
        "role": role,
        "media_kind": media_kind(extension),
        "size": item.size,
        "last_modified": item.last_modified,
        "etag": item.etag,
        "filename_metadata": filename_metadata(Path(item.relative_path).name),
        "extraction_requirements": _extraction_requirements(extension, role),
    }
    if role == "sidecar" and extension in GPS_SIDECAR_EXTENSIONS:
        record["sidecar_gps_metadata"] = _sidecar_gps_metadata(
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


def sidecar_gps_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate sidecar GPS parsing results across one grouped media set."""
    gps_records = [
        item["sidecar_gps_metadata"]
        for item in files
        if isinstance(item.get("sidecar_gps_metadata"), Mapping)
    ]
    point_count = sum(int(item.get("point_count") or 0) for item in gps_records)
    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_points = [
        item.get("first_point") for item in parsed_records if item.get("first_point")
    ]
    last_points = [item.get("last_point") for item in parsed_records if item.get("last_point")]
    return {
        "sidecar_file_count": len(gps_records),
        "parsed_sidecar_file_count": len(parsed_records),
        "point_count": point_count,
        "first_point": first_points[0] if first_points else None,
        "last_point": last_points[-1] if last_points else None,
    }


def sidecar_gps_points(files: Sequence[Mapping[str, Any]]) -> list[tuple[float, float]]:
    """Collect bounded parsed GPS points from file-level sidecar metadata."""

    return _gps_points_from_metadata(files, "sidecar_gps_metadata")


def embedded_gps_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate embedded media GPS extraction results across one grouped media set."""

    gps_records = [
        item["embedded_gps_metadata"]
        for item in files
        if isinstance(item.get("embedded_gps_metadata"), Mapping)
    ]
    point_count = sum(int(item.get("point_count") or 0) for item in gps_records)
    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_points = [
        item.get("first_point") for item in parsed_records if item.get("first_point")
    ]
    last_points = [item.get("last_point") for item in parsed_records if item.get("last_point")]
    return {
        "media_file_count": len(gps_records),
        "parsed_media_file_count": len(parsed_records),
        "point_count": point_count,
        "first_point": first_points[0] if first_points else None,
        "last_point": last_points[-1] if last_points else None,
    }


def embedded_gps_points(files: Sequence[Mapping[str, Any]]) -> list[tuple[float, float]]:
    """Collect bounded parsed GPS points from embedded media metadata."""

    return _gps_points_from_metadata(files, "embedded_gps_metadata")


def add_embedded_gps_metadata(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    endpoint_url: str | None,
    max_points: int,
    max_files: int,
    max_media_bytes: int,
    embedded_gps_loader: EmbeddedGpsLoader,
) -> None:
    """Attach embedded GPS metadata to up to ``max_files`` eligible media records."""

    remaining = max(0, max_files)
    for item in files:
        if remaining <= 0:
            return
        if item.get("role") != "media":
            continue
        extension = str(item.get("extension") or "")
        if not media_supports_embedded_gps(extension):
            continue
        size = int(item.get("size") or 0)
        if max_media_bytes > 0 and size > max_media_bytes:
            item["embedded_gps_metadata"] = build_embedded_gps_summary(
                [],
                parsed=False,
                reason=(
                    "skipped embedded GPS extraction because media size exceeds "
                    "max_embedded_gps_media_bytes"
                ),
            )
            remaining -= 1
            continue
        points = embedded_gps_loader(
            bucket,
            str(item["key"]),
            endpoint_url,
            max_points,
        )
        item["embedded_gps_metadata"] = build_embedded_gps_summary(
            points,
            parsed=True,
            reason=None if points else "no embedded GPS points extracted",
        )
        remaining -= 1


def _gps_points_from_metadata(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
) -> list[tuple[float, float]]:
    """Collect parsed GPS point samples from one metadata key across file records."""

    points: list[tuple[float, float]] = []
    for item in files:
        metadata = item.get(metadata_key)
        if not isinstance(metadata, Mapping):
            continue
        for point in metadata.get("points", []):
            if not isinstance(point, Sequence) or len(point) != 2:
                continue
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
    return points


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
    requirements: list[dict[str, str]] = []
    if extension in {".dng", ".jpeg", ".jpg"}:
        requirements.append(
            _extraction_requirement(
                "exiftool",
                "exiftool",
                "image EXIF/XMP metadata, capture time, GPS, camera model",
            )
        )
    if role == "media" and extension in {".insv", ".lrf", ".mov", ".mp4"}:
        requirements.extend(
            [
                _extraction_requirement(
                    "exiftool",
                    "exiftool",
                    "video container tags, capture time, GPS, camera model",
                ),
                _extraction_requirement(
                    "ffprobe",
                    "ffmpeg",
                    "video streams, duration, frame rate, codec, dimensions",
                ),
            ]
        )
    if extension in {".tif", ".tiff"}:
        requirements.extend(
            [
                _extraction_requirement(
                    "exiftool",
                    "exiftool",
                    "TIFF tags, camera metadata, capture time",
                ),
                _extraction_requirement(
                    "gdalinfo",
                    "gdal",
                    "raster CRS, transform, bounds, band count, nodata",
                ),
                _extraction_requirement(
                    "rasterio",
                    "rasterio",
                    "raster profile, bounds, band metadata, masks",
                ),
            ]
        )
    if role == "sidecar" and extension in GPS_SIDECAR_EXTENSIONS:
        requirements.append(
            _extraction_requirement(
                "sidecar_parser",
                "python",
                "GPS/timing hints from SRT, GPX, CSV, MRK, NAV, or OBS text",
            )
        )
    return requirements


def _extraction_requirement(tool: str, package: str, reason: str) -> dict[str, str]:
    """Build one planned extraction-requirement record."""
    return {
        "tool": tool,
        "package": package,
        "status": "planned",
        "reason": reason,
    }


def _sidecar_gps_metadata(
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
    metadata = build_sidecar_gps_summary(points, parsed=True, reason=None)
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
        points[round(index * last_index / (max_points - 1))]
        for index in range(max_points)
    ]


def file_role(extension: str) -> str:
    """Classify an extension as media, sidecar, or other."""
    if extension.lower() == ".lrv":
        return "sidecar"
    return shared_file_role(
        extension,
        extra_media_extensions=UNSORTED_MEDIA_EXTENSIONS,
        extra_sidecar_extensions=UNSORTED_SIDECAR_EXTENSIONS,
    )


def media_kind(extension: str) -> str:
    """Map an extension to the broad media kind used in the intake report."""
    if extension.lower() == ".lrv":
        return "sidecar"
    return shared_media_kind(
        extension,
        extra_video_extensions=UNSORTED_MEDIA_EXTENSIONS,
    )
