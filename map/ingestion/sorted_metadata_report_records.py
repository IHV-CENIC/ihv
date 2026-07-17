"""Build sorted-report set records from the current unsorted-intake contract.

This module owns the adapter that lets sorted-media validation reuse current intake behavior
while adding sorted-path evidence and cache-status metadata. S3 listing and report-envelope
assembly remain in :mod:`map.ingestion.metadata_report`.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping, Sequence

from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
    media_supports_embedded_gps as _media_supports_embedded_gps,
)
from map.ingestion.extractor_execution import (
    ExtractorRunner as _ExtractorRunner,
    RasterioReader as _RasterioReader,
)
import map.ingestion.metadata_report_files as _metadata_report_files
from map.ingestion.s3_scanner import SortedMediaObject as _SortedMediaObject
from map.ingestion.s3_text_objects import load_s3_text_object as _load_s3_text_object
from map.ingestion.spatial_kml import BlockPolygons as _BlockPolygons
from map.ingestion.sorted_paths import parse_sorted_set_path as _parse_sorted_set_path
from map.ingestion.sorted_set_metadata_coordinates import (
    coordinate_summary as _coordinate_summary,
)
from map.ingestion.unsorted_embedded_gps_cache import (
    cached_unsorted_embedded_gps_metadata as _cached_unsorted_embedded_gps_metadata,
)
from map.ingestion.unsorted_intake import UnsortedIntakeOptions as _UnsortedIntakeOptions
from map.ingestion.unsorted_intake_record_options import (
    build_unsorted_set_record_options as _build_unsorted_set_record_options,
)
from map.ingestion.unsorted_intake_sets import build_set_records as _build_set_records

if TYPE_CHECKING:
    from map.ingestion.metadata_report_options import MetadataReportOptions


def build_sorted_set_records(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    objects: Sequence[_SortedMediaObject],
    *,
    sidecar_loader: _metadata_report_files.SidecarLoader | None,
    embedded_gps_loader: _EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None,
    block_polygons: _BlockPolygons | None,
    extractor_runner: _ExtractorRunner | None,
    rasterio_reader: _RasterioReader | None,
) -> list[dict[str, Any]]:
    """Build sorted set records through the current unsorted intake assembly.

    Args:
        config: Sorted metadata report options shared with the report owner.
        bucket: S3 bucket containing the sorted objects.
        sorted_prefix: Prefix below which the objects were listed.
        objects: Normalized sorted-media objects to assemble into sets.
        sidecar_loader: Optional loader for text-sidecar content.
        embedded_gps_loader: Optional single-file embedded-GPS loader.
        embedded_gps_batch_loader: Optional batch embedded-GPS loader.
        block_polygons: Optional polygons used for spatial assignment.
        extractor_runner: Optional external extractor runner.
        rasterio_reader: Optional Rasterio reader for raster metadata.

    Returns:
        Set records with sorted-path metadata and cache status ready for validation.
    """

    intake_options = _UnsortedIntakeOptions(
        uri=config.uri,
        endpoint_url=config.endpoint_url,
        sorted_prefix=sorted_prefix,
        sample_limit=config.sample_limit,
        max_sets=None,
        max_sidecar_bytes=config.max_sidecar_bytes,
        parse_sidecar_content=config.parse_sidecar_content,
        block_kml_dir=config.block_kml_dir,
        parse_embedded_gps_content=config.parse_embedded_gps_content,
        max_embedded_gps_files_per_set=config.max_embedded_gps_files_per_set,
        max_embedded_gps_sets=config.max_embedded_gps_sets,
        max_embedded_gps_media_bytes=config.max_embedded_gps_media_bytes,
        embedded_gps_max_points=config.embedded_gps_max_points,
        embedded_gps_sample_every=config.embedded_gps_sample_every,
        skip_embedded_gps_when_sidecar_points=config.skip_embedded_gps_when_sidecar_points,
        embedded_gps_cache_root=config.embedded_gps_cache_root,
        record_extractor_outputs=config.record_extractor_outputs,
        extractor_local_root=config.extractor_local_root,
        max_extractor_output_bytes=config.max_extractor_output_bytes,
        extractor_s3_temp_root=config.extractor_s3_temp_root,
        max_extractor_input_bytes=config.max_extractor_input_bytes,
        extractor_workers=config.extractor_workers,
    )
    record_options = _build_unsorted_set_record_options(
        intake_options,
        max_sets=None,
        sidecar_loader=sidecar_loader,
        block_polygons=block_polygons,
        embedded_gps_loader=embedded_gps_loader,
        embedded_gps_batch_loader=embedded_gps_batch_loader,
        extractor_runner=extractor_runner,
        rasterio_reader=rasterio_reader,
    )
    cached_keys = _local_cached_embedded_gps_keys(
        config,
        bucket=bucket,
        objects=objects,
    )
    records = _build_set_records(
        bucket,
        sorted_prefix,
        list(objects),
        options=record_options,
    )
    _annotate_embedded_gps_cache_status(
        records,
        config=config,
        cached_keys=cached_keys,
    )
    return [
        adapt_sorted_set_record_for_validation(
            record,
            config=config,
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            sidecar_loader=sidecar_loader or _load_s3_text_object,
        )
        for record in records
    ]


def adapt_sorted_set_record_for_validation(
    record: Mapping[str, Any],
    *,
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    sidecar_loader: _metadata_report_files.SidecarLoader,
) -> dict[str, Any]:
    """Add sorted path and sidecar metadata to one current-intake set record.

    Args:
        record: Set record produced by the shared unsorted-intake builder.
        config: Sorted metadata report options controlling sidecar parsing.
        bucket: S3 bucket containing the set files.
        sorted_prefix: Prefix used to construct paired object keys.
        sidecar_loader: Loader for parseable text-sidecar content.

    Returns:
        A copied set record enriched for sorted-path validation.
    """

    adapted = dict(record)
    relative_parent = str(record.get("relative_set_path") or "").strip("/")
    path_parts = _parse_sorted_set_path(relative_parent)
    path_metadata = {
        "block_id": path_parts.block_id,
        "capture_date": path_parts.capture_date,
        "source": path_parts.source,
        "set_name": path_parts.set_name,
        "review_notes": list(path_parts.review_notes),
    }
    source_files = [dict(source_file) for source_file in record.get("files", [])]
    media_keys = {
        str(file_record["key"])
        for file_record in source_files
        if file_record.get("role") == "media"
    }
    sidecar_keys = {
        str(file_record["key"])
        for file_record in source_files
        if file_record.get("role") == "sidecar"
    }
    files: list[dict[str, Any]] = []
    for file_record in source_files:
        file_record["relative_parent"] = relative_parent
        file_record["path_metadata"] = path_metadata
        if file_record.get("role") == "media":
            linked_sidecars = _metadata_report_files.sidecars_for_media(
                str(file_record["relative_path"]),
                sorted_prefix=sorted_prefix,
                sidecar_keys=sidecar_keys,
            )
            file_record["sidecar_keys"] = _unique_strings(
                [*file_record.get("sidecar_keys", []), *linked_sidecars]
            )
        elif file_record.get("role") == "sidecar":
            file_record["paired_media_keys"] = _metadata_report_files.media_for_sidecar(
                str(file_record["relative_path"]),
                sorted_prefix=sorted_prefix,
                media_keys=media_keys,
            )
        _add_sorted_text_sidecar_metadata(
            file_record,
            config=config,
            bucket=bucket,
            sidecar_loader=sidecar_loader,
        )
        files.append(file_record)
    adapted["files"] = files
    extracted_metadata = dict(record.get("extracted_metadata") or {})
    extracted_metadata["classification"] = dict(record.get("classification") or {})
    extracted_metadata["coordinate_summary"] = _coordinate_summary(
        files,
        extracted_metadata.get("capture_geometry"),
        extracted_metadata.get("spatial_assignment"),
        sidecar_summary=extracted_metadata.get("sidecar_gps_summary") or {},
        embedded_summary=extracted_metadata.get("embedded_gps_summary") or {},
        altitude_summary=extracted_metadata.get("altitude_summary"),
    )
    adapted["extracted_metadata"] = extracted_metadata
    adapted["set_prefix"] = "/".join(
        part for part in (sorted_prefix.strip("/"), relative_parent) if part
    )
    return adapted


def _annotate_embedded_gps_cache_status(
    records: Sequence[Mapping[str, Any]],
    *,
    config: MetadataReportOptions,
    cached_keys: set[str],
) -> None:
    """Preserve sorted-report cache hit/miss metadata around current intake records."""

    if not config.embedded_gps_cache_root:
        return

    for record in records:
        for file_record in record.get("files", []):
            metadata = file_record.get("embedded_gps_metadata")
            if not isinstance(metadata, dict):
                continue
            key = str(metadata.get("reused_from_key") or file_record.get("key") or "")
            metadata["cache_status"] = "hit" if key in cached_keys else "miss"


def _local_cached_embedded_gps_keys(
    config: MetadataReportOptions,
    *,
    bucket: str,
    objects: Sequence[_SortedMediaObject],
) -> set[str]:
    """Return embedded-GPS keys cached before the current set build starts."""

    if not config.embedded_gps_cache_root or str(config.embedded_gps_cache_root).startswith(
        "s3:"
    ):
        return set()
    return {
        item.key
        for item in objects
        if _media_supports_embedded_gps(str(Path(item.relative_path).suffix).lower())
        and _cached_unsorted_embedded_gps_metadata(
            config.embedded_gps_cache_root,
            bucket,
            {
                "key": item.key,
                "etag": item.etag,
                "size": item.size,
                "last_modified": item.last_modified,
            },
            max_points=config.embedded_gps_max_points,
            sample_every=config.embedded_gps_sample_every,
        )
        is not None
    }


def _unique_strings(values: Sequence[Any]) -> list[str]:
    """Return non-empty strings in first-seen order."""

    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value or "")
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _add_sorted_text_sidecar_metadata(
    file_record: dict[str, Any],
    *,
    config: MetadataReportOptions,
    bucket: str,
    sidecar_loader: _metadata_report_files.SidecarLoader,
) -> None:
    """Preserve sorted-report text-sidecar summaries on current intake records."""

    extension = str(file_record.get("extension") or "")
    if (
        file_record.get("role") != "sidecar"
        or not config.parse_sidecar_content
        or extension not in _metadata_report_files.TEXT_SIDECAR_EXTENSIONS
    ):
        return
    file_record["sidecar_content_metadata"] = _metadata_report_files.sidecar_content_metadata(
        bucket=bucket,
        key=str(file_record["key"]),
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        sidecar_loader=sidecar_loader,
        extension=extension,
    )


__all__ = [
    "adapt_sorted_set_record_for_validation",
    "build_sorted_set_records",
]
