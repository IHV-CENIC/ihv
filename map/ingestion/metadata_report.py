"""Build fresh sorted-media metadata reports from S3 object inventory.

This module owns sorted-media listing, public report entrypoints, and report-envelope assembly.
Current-intake set adaptation and embedded-GPS cache annotation live in
``map.ingestion.sorted_metadata_report_records``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable, Mapping, Sequence

from map.ingestion.grouping_helpers import group_items_by_key as _group_items_by_key
from map.ingestion.metadata_report_files import (
    MEDIA_EXTENSIONS as _MEDIA_EXTENSIONS,
    SidecarLoader as _SidecarLoader,
    relative_parent as _relative_parent,
)
from map.ingestion.metadata_set_validation import (
    build_sorted_set_validation as _build_sorted_set_validation,
)
from map.ingestion.s3_inventory import (
    _is_scannable_object,
    list_s3_objects as _list_s3_objects,
)
from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI as _DEFAULT_SORTED_MEDIA_URI,
    ObjectLister as _ObjectLister,
    SortedMediaObject as _SortedMediaObject,
    parse_s3_uri as _parse_s3_uri,
)
from map.ingestion.sorted_metadata_report_records import (
    build_sorted_set_records as _build_sorted_set_records,
)
from map.ingestion.sorted_metadata_report_payload import (
    merge_sorted_metadata_report_payloads as _merge_sorted_metadata_report_payloads,
    metadata_report_payload as _metadata_report_payload,
)
from map.ingestion.sorted_set_report_cache import (
    cached_sorted_set_metadata_report as _cached_sorted_set_metadata_report,
    write_sorted_set_metadata_report_cache as _write_sorted_set_metadata_report_cache,
)
from scripts.json_helpers import write_json as _write_json

if TYPE_CHECKING:
    from map.ingestion.embedded_gps import EmbeddedGpsBatchLoader, EmbeddedGpsLoader
    from map.ingestion.extractor_outputs import ExtractorRunner, RasterioReader
    from map.ingestion.spatial_kml import BlockPolygons


@dataclass(frozen=True)
class MetadataReportOptions:
    """Options for generating a sorted-media metadata report."""

    uri: str = _DEFAULT_SORTED_MEDIA_URI
    endpoint_url: str | None = None
    sample_limit: int = 25
    max_sidecar_bytes: int = 64_000
    parse_sidecar_content: bool = True
    block_kml_dir: str | None = None
    parse_embedded_gps_content: bool = False
    max_embedded_gps_files_per_set: int = 0
    max_embedded_gps_sets: int = 0
    max_embedded_gps_media_bytes: int = 0
    embedded_gps_max_points: int = 500
    embedded_gps_sample_every: int = 1
    skip_embedded_gps_when_sidecar_points: bool = True
    embedded_gps_cache_root: str | None = None
    set_report_cache_root: str | None = None
    record_extractor_outputs: bool = False
    extractor_local_root: str | None = None
    max_extractor_output_bytes: int = 64_000
    extractor_s3_temp_root: str | None = None
    max_extractor_input_bytes: int = 0
    extractor_workers: int = 1
    exclude_derivative_outputs: bool = False
    max_extractor_media_files: int = 0


def build_sorted_media_metadata_report(
    options: MetadataReportOptions | None = None,
    *,
    object_lister: _ObjectLister | None = None,
    sidecar_loader: _SidecarLoader | None = None,
    embedded_gps_loader: EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> dict[str, Any]:
    """Build a fresh report from sorted S3 files without reusing sorter reports.

    Args:
        options: Optional report configuration.
        object_lister: Injectable S3 object lister for tests.
        sidecar_loader: Injectable text-sidecar loader for tests.
        embedded_gps_loader: Injectable single-file embedded-GPS loader for tests.
        embedded_gps_batch_loader: Injectable batch embedded-GPS loader for tests.
        block_polygons: Optional block polygons for spatial assignment.
        extractor_runner: Injectable external extractor runner for tests.
        rasterio_reader: Injectable Rasterio reader for tests.

    Returns:
        A report payload containing source metadata, summary counts, and per-file records.
    """

    config = options or MetadataReportOptions()
    bucket, sorted_prefix = _sorted_media_source(config)
    objects = _listed_sorted_objects(
        bucket,
        sorted_prefix,
        options=config,
        object_lister=object_lister,
        list_prefix=sorted_prefix,
    )
    return _build_sorted_media_metadata_report_from_objects(
        config,
        bucket,
        sorted_prefix,
        objects,
        sidecar_loader=sidecar_loader,
        embedded_gps_loader=embedded_gps_loader,
        embedded_gps_batch_loader=embedded_gps_batch_loader,
        block_polygons=block_polygons,
        extractor_runner=extractor_runner,
        rasterio_reader=rasterio_reader,
    )


def discover_sorted_media_metadata_sets(
    options: MetadataReportOptions | None = None,
    *,
    object_lister: _ObjectLister | None = None,
) -> list[str]:
    """Return sorted-media set paths that should be processed independently."""

    config = options or MetadataReportOptions()
    bucket, sorted_prefix = _sorted_media_source(config)
    objects = _listed_sorted_objects(
        bucket,
        sorted_prefix,
        options=config,
        object_lister=object_lister,
        list_prefix=sorted_prefix,
    )
    return [
        relative_parent
        for relative_parent, _members in _group_items_by_key(
            objects,
            lambda item: _relative_parent(item.relative_path),
        )
        if relative_parent
    ]


def build_sorted_media_metadata_report_for_set(
    relative_set_path: str,
    options: MetadataReportOptions | None = None,
    *,
    object_lister: _ObjectLister | None = None,
    sidecar_loader: _SidecarLoader | None = None,
    embedded_gps_loader: EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> dict[str, Any]:
    """Build a sorted-media metadata report for one set parent path.

    Args:
        relative_set_path: Set path relative to the configured sorted prefix.
        options: Optional report configuration.
        object_lister: Injectable S3 object lister for tests.
        sidecar_loader: Injectable text-sidecar loader for tests.
        embedded_gps_loader: Injectable single-file embedded-GPS loader for tests.
        embedded_gps_batch_loader: Injectable batch embedded-GPS loader for tests.
        block_polygons: Optional block polygons for spatial assignment.
        extractor_runner: Injectable external extractor runner for tests.
        rasterio_reader: Injectable Rasterio reader for tests.

    Returns:
        The per-set report payload, optionally loaded from the set cache.

    Raises:
        ValueError: If ``relative_set_path`` is empty after slash normalization.
    """

    config = options or MetadataReportOptions()
    relative_parent = relative_set_path.strip("/")
    if not relative_parent:
        raise ValueError("relative_set_path must not be empty")
    bucket, sorted_prefix = _sorted_media_source(config)
    list_prefix = "/".join((sorted_prefix, relative_parent)).strip("/") + "/"
    objects = _listed_sorted_objects(
        bucket,
        sorted_prefix,
        options=config,
        object_lister=object_lister,
        list_prefix=list_prefix,
    )
    objects = [
        item for item in objects if _relative_parent(item.relative_path) == relative_parent
    ]
    cached_report = _cached_sorted_set_metadata_report(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
    )
    if cached_report is not None:
        return cached_report
    report = _build_sorted_media_metadata_report_from_objects(
        config,
        bucket,
        sorted_prefix,
        objects,
        sidecar_loader=sidecar_loader,
        embedded_gps_loader=embedded_gps_loader,
        embedded_gps_batch_loader=embedded_gps_batch_loader,
        block_polygons=block_polygons,
        extractor_runner=extractor_runner,
        rasterio_reader=rasterio_reader,
    )
    _write_sorted_set_metadata_report_cache(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
        report,
    )
    return report


def merge_sorted_media_metadata_reports(
    reports: Iterable[Mapping[str, Any]],
    options: MetadataReportOptions | None = None,
) -> dict[str, Any]:
    """Merge per-set sorted metadata reports into the standard full-report shape.

    Args:
        reports: Per-set report payloads, in any order.
        options: Optional report configuration for the merged source envelope.

    Returns:
        One full sorted-media report payload.
    """

    config = options or MetadataReportOptions()
    bucket, sorted_prefix = _sorted_media_source(config)
    return _merge_sorted_metadata_report_payloads(
        reports,
        bucket=bucket,
        sorted_prefix=sorted_prefix,
        uri=config.uri,
    )


def _build_sorted_media_metadata_report_from_objects(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    objects: Sequence[_SortedMediaObject],
    *,
    sidecar_loader: _SidecarLoader | None,
    embedded_gps_loader: EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None,
    block_polygons: BlockPolygons | None,
    extractor_runner: ExtractorRunner | None,
    rasterio_reader: RasterioReader | None,
) -> dict[str, Any]:
    """Build a report payload from already listed sorted objects.

    Sorted validation keeps its path-versus-evidence checks, but set assembly intentionally
    uses the same current intake builder as the unsorted report. This keeps classification,
    sidecar pairing, embedded-GPS handling, split candidates, capture geometry, and I360
    grouping on one runtime path.
    """

    set_records = _build_sorted_set_records(
        config,
        bucket,
        sorted_prefix,
        objects,
        sidecar_loader=sidecar_loader,
        embedded_gps_loader=embedded_gps_loader,
        embedded_gps_batch_loader=embedded_gps_batch_loader,
        block_polygons=block_polygons,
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
    return _metadata_report_payload(
        bucket,
        sorted_prefix,
        config.uri,
        files,
        set_validation,
    )


def _sorted_media_source(config: MetadataReportOptions) -> tuple[str, str]:
    """Return normalized bucket and sorted prefix for metadata-report options."""

    bucket, prefix = _parse_s3_uri(config.uri)
    return bucket, prefix.strip("/")


def _listed_sorted_objects(
    bucket: str,
    sorted_prefix: str,
    *,
    options: MetadataReportOptions,
    object_lister: _ObjectLister | None,
    list_prefix: str,
) -> list[_SortedMediaObject]:
    """List and normalize sorted-media S3 objects under one prefix."""

    lister = object_lister or _list_s3_objects
    objects = [
        _SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, list_prefix, options.endpoint_url)
        if _is_scannable_object(payload)
    ]
    if options.exclude_derivative_outputs:
        objects = [item for item in objects if "/derivatives/" not in f"/{item.key}/"]
    if options.max_extractor_media_files > 0:
        media_keys = {
            item.key
            for item in objects
            if Path(item.relative_path).suffix.lower() in _MEDIA_EXTENSIONS
        }
        allowed_media_keys = set(sorted(media_keys)[: options.max_extractor_media_files])
        objects = [
            item
            for item in objects
            if item.key not in media_keys or item.key in allowed_media_keys
        ]
    return objects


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
    _write_json(path, report, create_parents=True, sort_keys=True)
    return path


__all__ = [
    "MetadataReportOptions",
    "build_sorted_media_metadata_report",
    "build_sorted_media_metadata_report_for_set",
    "discover_sorted_media_metadata_sets",
    "merge_sorted_media_metadata_reports",
    "write_sorted_media_metadata_report",
]
