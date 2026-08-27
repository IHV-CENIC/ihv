"""Assemble sorted-report records through the current unsorted-intake contract.

This module translates sorted-report options into current-intake options. It preserves
embedded-GPS cache evidence; sorted-path, sidecar, and coordinate adaptation belongs to
:mod:`map.ingestion.sorted_metadata_report_adaptation`.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping, Sequence

from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
    media_supports_embedded_gps as _media_supports_embedded_gps,
)
from map.ingestion.extractor_execution_contracts import (
    ExtractorRunner as _ExtractorRunner,
    RasterioReader as _RasterioReader,
)
from map.ingestion.metadata_file_contracts import SidecarLoader as _SidecarLoader
from map.ingestion.s3_media_objects import S3MediaObject as _S3MediaObject
from map.ingestion.s3_text_objects import load_s3_text_object as _load_s3_text_object
from map.ingestion.spatial_boundary_source import (
    SpatialBoundarySnapshot as _SpatialBoundarySnapshot,
)
from map.ingestion.sorted_metadata_report_adaptation import (
    adapt_sorted_set_record_for_validation as _adapt_sorted_set_record_for_validation,
)
from map.ingestion.unsorted_embedded_gps_cache import (
    cached_unsorted_embedded_gps_metadata as _cached_unsorted_embedded_gps_metadata,
)
from map.ingestion.unsorted_intake_options import (
    UnsortedIntakeOptions as _UnsortedIntakeOptions,
)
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
    objects: Sequence[_S3MediaObject],
    *,
    sidecar_loader: _SidecarLoader | None,
    embedded_gps_loader: _EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None,
    boundary_snapshot: _SpatialBoundarySnapshot | None,
    extractor_runner: _ExtractorRunner | None,
    rasterio_reader: _RasterioReader | None,
) -> list[dict[str, Any]]:
    """Build sorted set records through the current unsorted-intake assembly.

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

    intake_options = _UnsortedIntakeOptions(
        uri=config.uri,
        endpoint_url=config.endpoint_url,
        sorted_prefix=sorted_prefix,
        sample_limit=config.sample_limit,
        max_sets=None,
        max_sidecar_bytes=config.max_sidecar_bytes,
        parse_sidecar_content=config.parse_sidecar_content,
        boundary_source=config.boundary_source,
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
    objects: Sequence[_S3MediaObject],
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


__all__ = ["build_sorted_set_records"]
