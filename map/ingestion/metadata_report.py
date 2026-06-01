"""Fresh sorted-media metadata reporting from S3 object inventory."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.metadata_report_files import (
    CAMERA_SUFFIX_RE as _CAMERA_SUFFIX_RE,
    FILENAME_DATETIME_RE as _FILENAME_DATETIME_RE,
    MEDIA_EXTENSIONS,
    MS_BAND_RE as _MS_BAND_RE,
    POINT_RE as _POINT_RE,
    SIDECAR_EXTENSIONS,
    TEXT_SIDECAR_EXTENSIONS,
    SidecarLoader,
    extension as _extension,
    file_role as _file_role,
    filename_metadata as _filename_metadata,
    media_for_sidecar as _media_for_sidecar,
    media_kind as _media_kind,
    relative_parent as _relative_parent,
    sidecar_content_metadata as _sidecar_content_metadata,
    sidecars_for_media as _sidecars_for_media,
)

from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI,
    ObjectLister,
    SortedMediaObject,
    parse_s3_uri,
)
from map.ingestion.s3_inventory import list_s3_objects
from map.ingestion.sorted_paths import parse_sorted_set_path
from map.ingestion.summary_helpers import sorted_string_counts

CAMERA_SUFFIX_RE = _CAMERA_SUFFIX_RE
FILENAME_DATETIME_RE = _FILENAME_DATETIME_RE
MS_BAND_RE = _MS_BAND_RE
POINT_RE = _POINT_RE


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
    """Build a fresh report from sorted S3 files without reusing sorter reports.

    Args:
        options: Optional report configuration.
        object_lister: Injectable S3 object lister for tests.
        sidecar_loader: Injectable text-sidecar loader for tests.

    Returns:
        A report payload containing source metadata, summary counts, and per-file records.
    """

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
    """Generate and write the fresh sorted-media metadata report to JSON.

    Args:
        output_path: Destination JSON file path.
        options: Optional report configuration.

    Returns:
        The resolved output path written to disk.
    """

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
    """Load a bounded text sidecar object from S3.

    Args:
        bucket: Bucket containing the sidecar object.
        key: Object key to load.
        endpoint_url: Optional S3 endpoint override.
        max_bytes: Maximum byte count to accept before abandoning the load.

    Returns:
        The decoded text payload, or ``None`` when the object cannot be loaded or is too large.
    """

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
    """Build normalized report records for all discovered S3 objects.

    Args:
        bucket: Bucket that owns the scanned objects.
        objects: Normalized scanned objects.
        sorted_prefix: Root sorted-media prefix.
        endpoint_url: Optional S3 endpoint override.
        max_sidecar_bytes: Maximum sidecar payload size to parse.
        parse_sidecar_content: Whether textual sidecar content should be inspected.
        sidecar_loader: Loader used to fetch text-sidecar payloads.

    Returns:
        Sorted per-file report records.
    """

    sidecar_keys = {
        item.key for item in objects if _extension(item.relative_path) in SIDECAR_EXTENSIONS
    }
    media_keys = {
        item.key for item in objects if _extension(item.relative_path) in MEDIA_EXTENSIONS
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
    """Build one normalized metadata record for a scanned object.

    Args:
        bucket: Bucket that owns the scanned object.
        item: Scanned object to describe.
        sorted_prefix: Root sorted-media prefix.
        media_keys: Known media-object keys used for sidecar pairing.
        sidecar_keys: Known sidecar-object keys used for media pairing.
        endpoint_url: Optional S3 endpoint override.
        max_sidecar_bytes: Maximum sidecar payload size to parse.
        parse_sidecar_content: Whether textual sidecar content should be inspected.
        sidecar_loader: Loader used to fetch text-sidecar payloads.

    Returns:
        The normalized metadata record for the object.
    """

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
        record["sidecar_keys"] = _sidecars_for_media(
            item.relative_path,
            sorted_prefix=sorted_prefix,
            sidecar_keys=sidecar_keys,
        )
    elif role == "sidecar":
        record["paired_media_keys"] = _media_for_sidecar(
            item.relative_path,
            sorted_prefix=sorted_prefix,
            media_keys=media_keys,
        )
        if parse_sidecar_content and extension in TEXT_SIDECAR_EXTENSIONS:
            record["sidecar_content_metadata"] = _sidecar_content_metadata(
                bucket=bucket,
                key=item.key,
                endpoint_url=endpoint_url,
                max_sidecar_bytes=max_sidecar_bytes,
                sidecar_loader=sidecar_loader,
                extension=extension,
            )
    return record


def _summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate high-level counts across the per-file metadata records.

    Args:
        files: Normalized per-file metadata records.

    Returns:
        A summary block with counts by role, extension, media kind, and linked sidecars.
    """

    sidecar_link_count = sum(len(item.get("sidecar_keys", [])) for item in files)
    return {
        "file_count": len(files),
        "total_size": sum(int(item["size"]) for item in files),
        "by_role": sorted_string_counts(item["role"] for item in files),
        "by_extension": sorted_string_counts(item["extension"] for item in files),
        "by_media_kind": sorted_string_counts(item["media_kind"] for item in files),
        "media_sidecar_link_count": sidecar_link_count,
    }
