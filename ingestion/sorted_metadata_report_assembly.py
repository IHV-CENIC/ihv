"""Assemble complete sorted metadata reports through shared media set inspection.

This module owns sorted inspection, cache annotations, validation, and the report envelope.
It configures set inspection directly from sorted-report options and preserves
embedded-GPS cache evidence; sorted-path, sidecar, and coordinate adaptation belongs to
:mod:`ingestion.sorted_metadata_report_adaptation`.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping, Sequence

from ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
    media_supports_embedded_gps as _media_supports_embedded_gps,
)
from ingestion.extractor_execution_contracts import (
    ExtractorRunner as _ExtractorRunner,
    RasterioReader as _RasterioReader,
)
from ingestion.metadata_file_contracts import SidecarLoader as _SidecarLoader
from ingestion.s3_media_objects import S3MediaObject as _S3MediaObject
from ingestion.s3_text_objects import load_s3_text_object as _load_s3_text_object
from ingestion.spatial_boundary_source import (
    SpatialBoundarySnapshot as _SpatialBoundarySnapshot,
)
from ingestion.sorted_metadata_report_adaptation import (
    adapt_sorted_set_record_for_validation as _adapt_sorted_set_record_for_validation,
)
from ingestion.unsorted_embedded_gps_cache import (
    cached_unsorted_embedded_gps_metadata as _cached_unsorted_embedded_gps_metadata,
)
from ingestion.media_set_record_options import (
    build_media_set_record_options as _build_media_set_record_options,
)
from ingestion.unsorted_intake_sets import build_set_records as _build_set_records

from ingestion.metadata_set_validation import (
    build_sorted_set_validation as _build_sorted_set_validation,
)
from ingestion.sorted_metadata_report_merge import (
    merge_sorted_metadata_report_payloads as _merge_sorted_metadata_report_payloads,
)

if TYPE_CHECKING:
    from ingestion.metadata_report_options import MetadataReportOptions


def _build_sorted_set_records(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    objects: Sequence[_S3MediaObject],
    *,
    sidecar_loader: _SidecarLoader | None,
    embedded_gps_loader: _EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None,
    boundary_snapshot: _SpatialBoundarySnapshot | None,
    extractor_runner: _ExtractorRunner | None,
    rasterio_reader: _RasterioReader | None,
) -> list[dict[str, Any]]:
    """Build sorted set records with shared inspection and sorted-path adaptation.

    Args:
        config: Sorted metadata report options shared with the report owner.
        bucket: S3 bucket containing the sorted objects.
        sorted_prefix: Prefix below which the objects were listed.
        objects: Normalized sorted-media objects to assemble into sets.
        sidecar_loader: Optional loader for text-sidecar content.
        embedded_gps_loader: Optional single-file embedded-GPS loader.
        embedded_gps_batch_loader: Optional batch embedded-GPS loader.
        boundary_snapshot: Optional typed boundary source snapshot for spatial assignment.
        extractor_runner: Optional external extractor runner.
        rasterio_reader: Optional Rasterio reader for raster metadata.

    Returns:
        Set records with sorted-path metadata and cache status ready for validation.
    """

    record_options = _build_media_set_record_options(
        config,
        sorted_prefix=sorted_prefix,
        max_sets=None,
        sidecar_loader=sidecar_loader,
        boundary_snapshot=boundary_snapshot,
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
        _adapt_sorted_set_record_for_validation(
            record,
            config=config,
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            sidecar_loader=sidecar_loader or _load_s3_text_object,
        )
        for record in records
    ]


def _annotate_embedded_gps_cache_status(
    records: Sequence[Mapping[str, Any]],
    *,
    config: MetadataReportOptions,
    cached_keys: set[str],
) -> None:
    """Update existing embedded-GPS metadata dictionaries with cache evidence.

    When caching is enabled, select a reused source key before the current file key.
    Mark it as a hit only when it belongs to the cache snapshot taken before inspection.

    Args:
        records: Set records whose nested metadata dictionaries will be updated.
        config: Sorted report settings that enable or disable cache annotations.
        cached_keys: Matching local cache keys captured before this set build.
    """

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
    objects: Sequence[_S3MediaObject],
) -> set[str]:
    """Snapshot matching local cache keys before inspecting the current objects.

    Args:
        config: Cache location and embedded-GPS sampling settings.
        bucket: Bucket that owns the inventory objects.
        objects: Current set inventory used to validate local cache entries.

    Returns:
        Keys with matching local entries for GPS-capable objects. Return an empty
        set when caching is disabled or the cache root uses S3.
    """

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


def build_sorted_metadata_report_from_objects(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    objects: Sequence[_S3MediaObject],
    *,
    sidecar_loader: _SidecarLoader | None,
    embedded_gps_loader: _EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None,
    boundary_snapshot: _SpatialBoundarySnapshot | None,
    extractor_runner: _ExtractorRunner | None,
    rasterio_reader: _RasterioReader | None,
) -> dict[str, Any]:
    """Build a report payload from already listed sorted objects.

    Sorted validation keeps its path-versus-evidence checks, but set assembly intentionally
    uses the same current intake builder as the unsorted report. This keeps classification,
    sidecar pairing, embedded-GPS handling, split candidates, capture geometry, and I360
    grouping on one runtime path.

    Args:
        config: Sorted metadata report options.
        bucket: Source object bucket.
        sorted_prefix: Normalized sorted-media prefix.
        objects: Already listed sorted-media objects.
        sidecar_loader: Optional text-sidecar loader.
        embedded_gps_loader: Optional single-file embedded-GPS loader.
        embedded_gps_batch_loader: Optional batch embedded-GPS loader.
        boundary_snapshot: Optional typed boundary source snapshot for spatial assignment.
        extractor_runner: Optional external extractor runner.
        rasterio_reader: Optional Rasterio reader.

    Returns:
        Standard sorted metadata report envelope.
    """

    set_records = _build_sorted_set_records(
        config,
        bucket,
        sorted_prefix,
        objects,
        sidecar_loader=sidecar_loader,
        embedded_gps_loader=embedded_gps_loader,
        embedded_gps_batch_loader=embedded_gps_batch_loader,
        boundary_snapshot=boundary_snapshot,
        extractor_runner=extractor_runner,
        rasterio_reader=rasterio_reader,
    )
    files = [
        file_record
        for set_record in set_records
        for file_record in set_record.get("files", [])
    ]
    set_metadata_by_parent = {
        str(set_record["relative_set_path"]): dict(set_record.get("extracted_metadata") or {})
        for set_record in set_records
    }
    set_validation = _build_sorted_set_validation(
        bucket,
        files,
        sorted_prefix=sorted_prefix,
        set_metadata_by_parent=set_metadata_by_parent,
    )
    return _merge_sorted_metadata_report_payloads(
        [{"files": files, "set_validation": set_validation}],
        bucket=bucket,
        sorted_prefix=sorted_prefix,
        uri=config.uri,
    )


__all__ = ["build_sorted_metadata_report_from_objects"]
