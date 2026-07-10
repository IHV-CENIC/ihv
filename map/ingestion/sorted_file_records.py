"""Sorted-media file-record builders for metadata reports."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.extractor_outputs import ExtractorOutputConfig
from map.ingestion.extractor_requirements import extraction_requirements
from map.ingestion.metadata_report_files import (
    MEDIA_EXTENSIONS,
    SIDECAR_EXTENSIONS,
    TEXT_SIDECAR_EXTENSIONS,
    SidecarLoader,
    extension as metadata_extension,
    file_role,
    media_for_sidecar,
    media_kind,
    relative_parent as metadata_relative_parent,
    scanned_file_record,
    sidecar_content_metadata,
    sidecars_for_media,
)
from map.ingestion.s3_scanner import SortedMediaObject
from map.ingestion.sorted_paths import parse_sorted_set_path
from map.ingestion.unsorted_intake_sidecar_gps import (
    GPS_SIDECAR_EXTENSIONS,
    sidecar_gps_metadata,
)


@dataclass(frozen=True)
class SortedFileRecordOptions:
    """Settings shared while building sorted metadata file records."""

    sorted_prefix: str
    endpoint_url: str | None
    max_sidecar_bytes: int
    parse_sidecar_content: bool
    sidecar_loader: SidecarLoader
    extractor_output_config: ExtractorOutputConfig | None


def build_sorted_file_records(
    bucket: str,
    objects: list[SortedMediaObject],
    *,
    options: SortedFileRecordOptions,
) -> list[dict[str, Any]]:
    """Build normalized report records for all discovered sorted S3 objects.

    Args:
        bucket: Bucket that owns the scanned objects.
        objects: Normalized scanned objects.
        options: Settings shared by each file record.

    Returns:
        Sorted per-file report records with sidecar links, path metadata, and extractor
        requirements attached.
    """

    sidecar_keys = {
        item.key
        for item in objects
        if metadata_extension(item.relative_path) in SIDECAR_EXTENSIONS
    }
    media_keys = {
        item.key
        for item in objects
        if metadata_extension(item.relative_path) in MEDIA_EXTENSIONS
    }
    return [
        _sorted_file_record(
            bucket,
            item,
            media_keys=media_keys,
            sidecar_keys=sidecar_keys,
            options=options,
        )
        for item in sorted(objects, key=lambda candidate: candidate.key)
    ]


def _sorted_file_record(
    bucket: str,
    item: SortedMediaObject,
    *,
    media_keys: set[str],
    sidecar_keys: set[str],
    options: SortedFileRecordOptions,
) -> dict[str, Any]:
    """Build one normalized metadata record for a scanned sorted object."""

    relative_parent = metadata_relative_parent(item.relative_path)
    path_parts = parse_sorted_set_path(relative_parent)
    extension = metadata_extension(item.relative_path)
    role = file_role(extension)
    requirements = extraction_requirements(extension, role)
    record = scanned_file_record(
        bucket,
        item,
        extension=extension,
        role=role,
        media_kind_name=media_kind(extension),
        requirements=requirements,
        extractor_output_config=options.extractor_output_config,
    )
    record.update(
        {
            "bucket": item.bucket,
            "relative_parent": relative_parent,
            "stem": Path(item.relative_path).stem,
            "path_metadata": {
                "block_id": path_parts.block_id,
                "capture_date": path_parts.capture_date,
                "source": path_parts.source,
                "set_name": path_parts.set_name,
                "review_notes": list(path_parts.review_notes),
            },
        }
    )
    if role == "media":
        record["sidecar_keys"] = sidecars_for_media(
            item.relative_path,
            sorted_prefix=options.sorted_prefix,
            sidecar_keys=sidecar_keys,
        )
    elif role == "sidecar":
        record["paired_media_keys"] = media_for_sidecar(
            item.relative_path,
            sorted_prefix=options.sorted_prefix,
            media_keys=media_keys,
        )
        if extension in GPS_SIDECAR_EXTENSIONS:
            record["sidecar_gps_metadata"] = sidecar_gps_metadata(
                bucket,
                item.key,
                extension,
                options.endpoint_url,
                options.max_sidecar_bytes,
                options.parse_sidecar_content,
                options.sidecar_loader,
            )
        if options.parse_sidecar_content and extension in TEXT_SIDECAR_EXTENSIONS:
            record["sidecar_content_metadata"] = sidecar_content_metadata(
                bucket=bucket,
                key=item.key,
                endpoint_url=options.endpoint_url,
                max_sidecar_bytes=options.max_sidecar_bytes,
                sidecar_loader=options.sidecar_loader,
                extension=extension,
            )
    return record
