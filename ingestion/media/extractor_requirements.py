"""Plan external metadata extractor requirements for map-ingestion reports."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def extraction_requirements(extension: str, role: str) -> list[dict[str, str]]:
    """List the metadata extraction steps needed for a file type.

    Args:
        extension: Lowercase or normalized file extension.
        role: Report role such as ``media`` or ``sidecar``.

    Returns:
        Planned extractor records with tool, package, status, and reason fields.
    """

    requirements: list[dict[str, str]] = []
    if extension in {".arw", ".dng", ".heic", ".heif", ".hif", ".jpeg", ".jpg", ".png"}:
        requirements.append(
            _extraction_requirement(
                "exiftool",
                "exiftool",
                "image EXIF/XMP metadata, capture time, GPS, camera model",
            )
        )
    if role == "media" and extension in {".insv", ".lrf", ".m4v", ".mov", ".mp4"}:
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
    if role == "sidecar" and extension in {".csv", ".gpx", ".mrk", ".nav", ".obs", ".srt"}:
        requirements.append(
            _extraction_requirement(
                "sidecar_parser",
                "python",
                "GPS/timing hints from SRT, GPX, CSV, MRK, NAV, or OBS text",
            )
        )
    return requirements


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


def _extraction_requirement(tool: str, package: str, reason: str) -> dict[str, str]:
    """Build one normalized planned-extractor record."""

    return {
        "tool": tool,
        "package": package,
        "status": "planned",
        "reason": reason,
    }


__all__ = [
    "extraction_requirements",
    "required_extractor_packages",
    "required_tools",
]
