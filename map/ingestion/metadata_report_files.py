"""File metadata and sidecar pairing helpers for sorted-media metadata reports."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
import re
from pathlib import Path
from typing import Any, Callable

from map.ingestion.extractor_recording import (
    ExtractorOutputConfig,
    extractor_outputs_for_key,
)

MEDIA_EXTENSIONS = {
    ".dng",
    ".heic",
    ".heif",
    ".insv",
    ".jpeg",
    ".jpg",
    ".lrv",
    ".m4v",
    ".mov",
    ".mp4",
    ".png",
    ".ply",
    ".tif",
    ".tiff",
}
SIDECAR_EXTENSIONS = {
    ".csv",
    ".db",
    ".gpx",
    ".json",
    ".mrk",
    ".nav",
    ".obs",
    ".srt",
    ".txt",
    ".xml",
    ".xmp",
}
TEXT_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".json", ".srt", ".txt", ".xml", ".xmp"}
FILENAME_DATETIME_RE = re.compile(r"(?P<date>20\d{6})[_-]?(?P<time>\d{6})?")
POINT_RE = re.compile(r"(?:^|_)point(?P<point>\d+)(?:\.|_|$)", re.IGNORECASE)
MS_BAND_RE = re.compile(r"_MS_(?P<band>G|R|RE|NIR)(?:_|\.|$)", re.IGNORECASE)
CAMERA_SUFFIX_RE = re.compile(r"_(?P<camera>[DF])(?:_|\.|$)", re.IGNORECASE)

SidecarLoader = Callable[[str, str, str | None, int], str | None]


def scanned_file_record(
    bucket: str,
    item: Any,
    *,
    extension: str,
    role: str,
    media_kind_name: str,
    requirements: Sequence[Mapping[str, Any]],
    extractor_output_config: ExtractorOutputConfig | None = None,
) -> dict[str, Any]:
    """Build the common metadata report fields for one scanned object."""

    relative_path = str(item.relative_path)
    record = {
        "key": item.key,
        "uri": f"s3://{bucket}/{item.key}",
        "relative_path": relative_path,
        "file_name": Path(relative_path).name,
        "extension": extension,
        "role": role,
        "media_kind": media_kind_name,
        "size": item.size,
        "last_modified": item.last_modified,
        "etag": item.etag,
        "filename_metadata": filename_metadata(Path(relative_path).name),
        "extraction_requirements": [dict(requirement) for requirement in requirements],
    }
    outputs = extractor_outputs_for_key(
        item.key,
        requirements,
        extractor_output_config,
        bucket=bucket,
        size=item.size,
    )
    if outputs:
        record["extractor_outputs"] = outputs
    return record


def sidecars_for_media(
    relative_path: str,
    *,
    sorted_prefix: str,
    sidecar_keys: set[str],
) -> list[str]:
    """Collect matching sidecar keys for one media object."""
    parent = relative_parent(relative_path)
    stem = Path(relative_path).stem
    keys = []
    for ext in sorted(SIDECAR_EXTENSIONS):
        for suffix in (ext, ext.upper()):
            key = f"{sorted_prefix}/{parent}/{stem}{suffix}".strip("/")
            if key in sidecar_keys:
                keys.append(key)
    return keys


def media_for_sidecar(
    relative_path: str,
    *,
    sorted_prefix: str,
    media_keys: set[str],
) -> list[str]:
    """Collect matching media keys for one sidecar object."""
    parent = relative_parent(relative_path)
    stem = Path(relative_path).stem
    keys = []
    for ext in sorted(MEDIA_EXTENSIONS):
        for suffix in (ext, ext.upper()):
            key = f"{sorted_prefix}/{parent}/{stem}{suffix}".strip("/")
            if key in media_keys:
                keys.append(key)
    return keys


def sidecar_content_metadata(
    *,
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    sidecar_loader: SidecarLoader,
    extension: str,
) -> dict[str, Any]:
    """Load and summarize parseable text-sidecar content."""
    text = sidecar_loader(bucket, key, endpoint_url, max_sidecar_bytes)
    if text is None:
        return {"parsed": False, "reason": "not loaded or exceeded max_sidecar_bytes"}
    lines = text.splitlines()
    metadata: dict[str, Any] = {
        "parsed": True,
        "line_count": len(lines),
        "byte_count": len(text.encode("utf-8")),
    }
    if extension == ".srt":
        metadata.update(_srt_metadata(lines))
    return metadata


def filename_metadata(file_name: str) -> dict[str, Any]:
    """Extract structured hints encoded in a media or sidecar file name."""
    match = FILENAME_DATETIME_RE.search(file_name)
    metadata: dict[str, Any] = {}
    if match:
        metadata["date_token"] = match.group("date")
        metadata["time_token"] = match.group("time")
    point = POINT_RE.search(file_name)
    if point:
        metadata["point_index"] = int(point.group("point"))
    band = MS_BAND_RE.search(file_name)
    if band:
        metadata["multispectral_band"] = band.group("band").upper()
    camera = CAMERA_SUFFIX_RE.search(file_name)
    if camera:
        metadata["camera_suffix"] = camera.group("camera").upper()
    return metadata


def relative_parent(relative_path: str) -> str:
    """Return the normalized parent path for a relative object path."""
    parent = str(Path(relative_path).parent)
    return "" if parent == "." else parent


def extension(path: str) -> str:
    """Return the lowercased suffix for a path-like string."""
    return Path(path).suffix.lower()


def file_role(
    ext: str,
    *,
    extra_media_extensions: Collection[str] = (),
    extra_sidecar_extensions: Collection[str] = (),
) -> str:
    """Classify a file extension as media, sidecar, or other."""
    if ext in MEDIA_EXTENSIONS or ext in extra_media_extensions:
        return "media"
    if ext in SIDECAR_EXTENSIONS or ext in extra_sidecar_extensions:
        return "sidecar"
    return "other"


def media_kind(
    ext: str,
    *,
    extra_video_extensions: Collection[str] = (),
) -> str:
    """Map a file extension to the higher-level media kind used in reports."""
    if (
        ext in {".insv", ".lrf", ".lrv", ".m4v", ".mov", ".mp4"}
        or ext in extra_video_extensions
    ):
        return "video"
    if ext in {".dng", ".heic", ".heif", ".jpeg", ".jpg", ".png"}:
        return "image"
    if ext in {".tif", ".tiff"}:
        return "raster"
    if ext == ".ply":
        return "point_cloud"
    return "metadata"


def _srt_metadata(lines: list[str]) -> dict[str, Any]:
    """Summarize timestamp markers from SRT subtitle lines."""
    timing_lines = [line for line in lines if "-->" in line]
    return {
        "srt_timing_count": len(timing_lines),
        "first_timing": timing_lines[0] if timing_lines else None,
        "last_timing": timing_lines[-1] if timing_lines else None,
    }
