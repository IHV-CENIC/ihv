"""Fresh sorted-media metadata reporting from S3 object inventory."""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI,
    ObjectLister,
    SortedMediaObject,
    list_s3_objects,
    parse_s3_uri,
)
from map.ingestion.sorted_paths import parse_sorted_set_path

MEDIA_EXTENSIONS = {
    ".dng",
    ".insv",
    ".jpeg",
    ".jpg",
    ".lrv",
    ".mov",
    ".mp4",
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
}
TEXT_SIDECAR_EXTENSIONS = {".csv", ".gpx", ".json", ".srt", ".txt", ".xml"}
FILENAME_DATETIME_RE = re.compile(r"(?P<date>20\d{6})[_-]?(?P<time>\d{6})?")
POINT_RE = re.compile(r"(?:^|_)point(?P<point>\d+)(?:\.|_|$)", re.IGNORECASE)
MS_BAND_RE = re.compile(r"_MS_(?P<band>G|R|RE|NIR)(?:_|\.|$)", re.IGNORECASE)
CAMERA_SUFFIX_RE = re.compile(r"_(?P<camera>[DF])(?:_|\.|$)", re.IGNORECASE)

SidecarLoader = Callable[[str, str, str | None, int], str | None]


@dataclass(frozen=True)
class MetadataReportOptions:
    """Options for generating a sorted-media metadata report."""

    uri: str = DEFAULT_SORTED_MEDIA_URI
    endpoint_url: str | None = None
    max_sidecar_bytes: int = 64_000
    parse_sidecar_content: bool = True


def build_sorted_media_metadata_report(
    options: MetadataReportOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: SidecarLoader | None = None,
) -> dict[str, Any]:
    """Build a fresh report from sorted S3 files without reusing sorter reports."""

    config = options or MetadataReportOptions()
    bucket, prefix = parse_s3_uri(config.uri)
    sorted_prefix = prefix.strip("/")
    lister = object_lister or list_s3_objects
    objects = [
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, sorted_prefix, config.endpoint_url)
        if str(payload.get("Key") or "").strip("/")
    ]
    files = _file_records(
        bucket,
        objects,
        sorted_prefix=sorted_prefix,
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        parse_sidecar_content=config.parse_sidecar_content,
        sidecar_loader=sidecar_loader or load_s3_text_object,
    )
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": sorted_prefix,
            "uri": config.uri,
        },
        "summary": _summary(files),
        "files": files,
    }


def write_sorted_media_metadata_report(
    output_path: str | Path,
    options: MetadataReportOptions | None = None,
) -> Path:
    """Generate and write the fresh sorted-media metadata report to JSON."""

    path = Path(output_path)
    report = build_sorted_media_metadata_report(options)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def load_s3_text_object(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_bytes: int,
) -> str | None:
    """Load a bounded text sidecar object from S3."""

    command = ["aws"]
    if endpoint_url:
        command.extend(["--endpoint-url", endpoint_url])
    command.extend(["s3", "cp", f"s3://{bucket}/{key}", "-"])
    proc = subprocess.run(command, check=False, capture_output=True)
    if proc.returncode != 0 or len(proc.stdout) > max_bytes:
        return None
    return proc.stdout.decode("utf-8", errors="replace")


def _file_records(
    bucket: str,
    objects: list[SortedMediaObject],
    *,
    sorted_prefix: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> list[dict[str, Any]]:
    sidecar_keys = {
        item.key
        for item in objects
        if _extension(item.relative_path) in SIDECAR_EXTENSIONS
    }
    media_keys = {
        item.key
        for item in objects
        if _extension(item.relative_path) in MEDIA_EXTENSIONS
    }
    return [
        _file_record(
            bucket,
            item,
            sorted_prefix=sorted_prefix,
            media_keys=media_keys,
            sidecar_keys=sidecar_keys,
            endpoint_url=endpoint_url,
            max_sidecar_bytes=max_sidecar_bytes,
            parse_sidecar_content=parse_sidecar_content,
            sidecar_loader=sidecar_loader,
        )
        for item in sorted(objects, key=lambda candidate: candidate.key)
    ]


def _file_record(
    bucket: str,
    item: SortedMediaObject,
    *,
    sorted_prefix: str,
    media_keys: set[str],
    sidecar_keys: set[str],
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    relative_parent = _relative_parent(item.relative_path)
    path_parts = parse_sorted_set_path(relative_parent)
    extension = _extension(item.relative_path)
    role = _file_role(extension)
    record = {
        "bucket": item.bucket,
        "key": item.key,
        "uri": f"s3://{bucket}/{item.key}",
        "relative_path": item.relative_path,
        "relative_parent": relative_parent,
        "file_name": Path(item.relative_path).name,
        "stem": Path(item.relative_path).stem,
        "extension": extension,
        "role": role,
        "media_kind": _media_kind(extension),
        "size": item.size,
        "last_modified": item.last_modified,
        "etag": item.etag,
        "path_metadata": {
            "block_id": path_parts.block_id,
            "capture_date": path_parts.capture_date,
            "source": path_parts.source,
            "set_name": path_parts.set_name,
            "review_notes": list(path_parts.review_notes),
        },
        "filename_metadata": _filename_metadata(Path(item.relative_path).name),
    }
    if role == "media":
        record["sidecar_keys"] = _sidecars_for_media(item, sorted_prefix, sidecar_keys)
    elif role == "sidecar":
        record["paired_media_keys"] = _media_for_sidecar(item, sorted_prefix, media_keys)
        if parse_sidecar_content and extension in TEXT_SIDECAR_EXTENSIONS:
            record["sidecar_content_metadata"] = _sidecar_content_metadata(
                bucket,
                item.key,
                endpoint_url,
                max_sidecar_bytes,
                sidecar_loader,
                extension,
            )
    return record


def _sidecars_for_media(
    item: SortedMediaObject,
    sorted_prefix: str,
    sidecar_keys: set[str],
) -> list[str]:
    parent = _relative_parent(item.relative_path)
    stem = Path(item.relative_path).stem
    keys = []
    for extension in sorted(SIDECAR_EXTENSIONS):
        for suffix in (extension, extension.upper()):
            key = f"{sorted_prefix}/{parent}/{stem}{suffix}".strip("/")
            if key in sidecar_keys:
                keys.append(key)
    return keys


def _media_for_sidecar(
    item: SortedMediaObject,
    sorted_prefix: str,
    media_keys: set[str],
) -> list[str]:
    parent = _relative_parent(item.relative_path)
    stem = Path(item.relative_path).stem
    keys = []
    for extension in sorted(MEDIA_EXTENSIONS):
        for suffix in (extension, extension.upper()):
            key = f"{sorted_prefix}/{parent}/{stem}{suffix}".strip("/")
            if key in media_keys:
                keys.append(key)
    return keys


def _sidecar_content_metadata(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    sidecar_loader: SidecarLoader,
    extension: str,
) -> dict[str, Any]:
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


def _srt_metadata(lines: list[str]) -> dict[str, Any]:
    timing_lines = [line for line in lines if "-->" in line]
    return {
        "srt_timing_count": len(timing_lines),
        "first_timing": timing_lines[0] if timing_lines else None,
        "last_timing": timing_lines[-1] if timing_lines else None,
    }


def _filename_metadata(file_name: str) -> dict[str, Any]:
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


def _summary(files: list[Mapping[str, Any]]) -> dict[str, Any]:
    by_role = Counter(str(item["role"]) for item in files)
    by_extension = Counter(str(item["extension"]) for item in files)
    by_media_kind = Counter(str(item["media_kind"]) for item in files)
    sidecar_link_count = sum(len(item.get("sidecar_keys", [])) for item in files)
    return {
        "file_count": len(files),
        "total_size": sum(int(item["size"]) for item in files),
        "by_role": dict(sorted(by_role.items())),
        "by_extension": dict(sorted(by_extension.items())),
        "by_media_kind": dict(sorted(by_media_kind.items())),
        "media_sidecar_link_count": sidecar_link_count,
    }


def _relative_parent(relative_path: str) -> str:
    parent = str(Path(relative_path).parent)
    return "" if parent == "." else parent


def _extension(path: str) -> str:
    return Path(path).suffix.lower()


def _file_role(extension: str) -> str:
    if extension in MEDIA_EXTENSIONS:
        return "media"
    if extension in SIDECAR_EXTENSIONS:
        return "sidecar"
    return "other"


def _media_kind(extension: str) -> str:
    if extension in {".insv", ".lrv", ".mov", ".mp4"}:
        return "video"
    if extension in {".dng", ".jpeg", ".jpg"}:
        return "image"
    if extension in {".tif", ".tiff"}:
        return "raster"
    if extension == ".ply":
        return "point_cloud"
    return "metadata"
