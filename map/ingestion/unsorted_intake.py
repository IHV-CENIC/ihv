"""Unsorted S3 intake scanning and sorting-candidate planning."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
)
from map.ingestion.extractor_outputs import (
    ExtractorRunner as _ExtractorRunner,
    RasterioReader as _RasterioReader,
)
from map.ingestion.metadata_report_files import SidecarLoader as _SidecarLoader
from map.ingestion.s3_scanner import (
    ObjectLister as _ObjectLister,
    parse_s3_uri as _parse_s3_uri,
)
from map.ingestion.s3_inventory import list_s3_objects as _list_s3_objects
from map.ingestion.spatial_kml import BlockPolygons as _BlockPolygons
from map.ingestion.unsorted_intake_sets import build_set_records as _build_set_records
from map.ingestion.unsorted_intake_inventory import (
    discovered_unsorted_set_paths as _discovered_unsorted_set_paths,
    listed_unsorted_objects as _listed_unsorted_objects,
    set_listing_prefix as _set_listing_prefix,
)
from map.ingestion.unsorted_intake_record_options import (
    build_unsorted_set_record_options as _build_unsorted_set_record_options,
)
from map.ingestion.unsorted_intake_report_payload import (
    build_unsorted_intake_report_payload as _build_unsorted_intake_report_payload,
    merge_unsorted_intake_report_payload as _merge_unsorted_intake_report_payload,
)
from map.ingestion.unsorted_intake_paths import group_path as _unsorted_group_path
from scripts.json_helpers import write_json as _write_json
from map.ingestion.unsorted_set_report_cache import (
    read_unsorted_set_report_cache as _read_unsorted_set_report_cache,
    unsorted_set_report_cache_path as _unsorted_set_report_cache_path,
    write_unsorted_set_report_cache as _write_unsorted_set_report_cache,
)

DEFAULT_UNSORTED_MEDIA_URI = "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"
DEFAULT_SORTED_PREFIX = "IHV_UPLOAD/_sorted_data/BLOCKS"


@dataclass(frozen=True)
class UnsortedIntakeOptions:
    """Options for unsorted upload intake scanning."""

    uri: str = DEFAULT_UNSORTED_MEDIA_URI
    endpoint_url: str | None = None
    sorted_prefix: str = DEFAULT_SORTED_PREFIX
    sample_limit: int = 25
    max_sets: int | None = None
    max_sidecar_bytes: int = 64_000
    parse_sidecar_content: bool = False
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
    partial_output_root: str | None = None
    processed_copy_report_path: str | None = None
    record_extractor_outputs: bool = False
    extractor_local_root: str | None = None
    max_extractor_output_bytes: int = 64_000
    extractor_s3_temp_root: str | None = None
    max_extractor_input_bytes: int = 0
    extractor_workers: int = 1


def build_unsorted_media_intake_report(
    options: UnsortedIntakeOptions | None = None,
    *,
    object_lister: _ObjectLister | None = None,
    sidecar_loader: _SidecarLoader | None = None,
    block_polygons: _BlockPolygons | None = None,
    embedded_gps_loader: _EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None = None,
    extractor_runner: _ExtractorRunner | None = None,
    rasterio_reader: _RasterioReader | None = None,
) -> dict[str, Any]:
    """Build an unsorted-media intake manifest from S3 object inventory.

    Args:
        options: Intake scanning, metadata extraction, cache, and destination settings.
        object_lister: Optional replacement for S3 inventory listing.
        sidecar_loader: Optional text-object loader used for SRT, MRK, GPX, and CSV sidecars.
        block_polygons: Preloaded block polygons; when omitted, ``options.block_kml_dir`` is
            parsed once and shared across set records.
        embedded_gps_loader: Optional single-file embedded GPS loader.
        embedded_gps_batch_loader: Optional batch embedded GPS loader.
        extractor_runner: Optional process runner for external metadata tools.
        rasterio_reader: Optional Rasterio reader used when recording extractor outputs.

    Returns:
        The serialized unsorted-media report payload.
    """

    config = options or UnsortedIntakeOptions()
    bucket, prefix = _parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    lister = object_lister or _list_s3_objects
    objects = _listed_unsorted_objects(
        bucket,
        unsorted_prefix,
        endpoint_url=config.endpoint_url,
        processed_copy_report_path=config.processed_copy_report_path,
        lister=lister,
    )
    sets = _build_set_records(
        bucket,
        unsorted_prefix,
        objects,
        options=_build_unsorted_set_record_options(
            config,
            max_sets=config.max_sets,
            sidecar_loader=sidecar_loader,
            block_polygons=block_polygons,
            embedded_gps_loader=embedded_gps_loader,
            embedded_gps_batch_loader=embedded_gps_batch_loader,
            extractor_runner=extractor_runner,
            rasterio_reader=rasterio_reader,
        ),
    )
    return _build_unsorted_intake_report_payload(
        bucket,
        unsorted_prefix,
        config.uri,
        objects,
        sets,
    )


def discover_unsorted_media_intake_sets(
    options: UnsortedIntakeOptions | None = None,
    *,
    object_lister: _ObjectLister | None = None,
) -> list[str]:
    """Discover grouped unsorted media set paths without extracting metadata."""

    config = options or UnsortedIntakeOptions()
    bucket, prefix = _parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    objects = _listed_unsorted_objects(
        bucket,
        unsorted_prefix,
        endpoint_url=config.endpoint_url,
        processed_copy_report_path=config.processed_copy_report_path,
        lister=object_lister or _list_s3_objects,
    )
    return _discovered_unsorted_set_paths(objects, max_sets=config.max_sets)


def build_unsorted_media_intake_report_for_set(
    relative_set_path: str,
    options: UnsortedIntakeOptions | None = None,
    *,
    object_lister: _ObjectLister | None = None,
    sidecar_loader: _SidecarLoader | None = None,
    block_polygons: _BlockPolygons | None = None,
    embedded_gps_loader: _EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None = None,
    extractor_runner: _ExtractorRunner | None = None,
    rasterio_reader: _RasterioReader | None = None,
) -> dict[str, Any]:
    """Build an unsorted intake report containing one grouped media set.

    Args:
        relative_set_path: Group path relative to the configured unsorted prefix.
        options: Intake scanning, extraction, cache, and destination settings.
        object_lister: Optional replacement for S3 inventory listing.
        sidecar_loader: Optional text-object loader used for sidecar metadata.
        block_polygons: Preloaded block polygons for spatial assignment.
        embedded_gps_loader: Optional single-file embedded GPS loader.
        embedded_gps_batch_loader: Optional batch embedded GPS loader.
        extractor_runner: Optional process runner for external metadata tools.
        rasterio_reader: Optional Rasterio reader used when recording extractor outputs.

    Returns:
        A standard unsorted-media report payload scoped to the requested set.
    """

    config = options or UnsortedIntakeOptions()
    bucket, prefix = _parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    lister = object_lister or _list_s3_objects
    objects = _listed_unsorted_objects(
        bucket,
        _set_listing_prefix(unsorted_prefix, relative_set_path),
        endpoint_url=config.endpoint_url,
        processed_copy_report_path=config.processed_copy_report_path,
        lister=lister,
        sorted_prefix=unsorted_prefix,
    )
    set_objects = [
        item
        for item in objects
        if _unsorted_group_path(item.relative_path) == relative_set_path
    ]
    cache_path = _unsorted_set_report_cache_path(
        config,
        relative_set_path,
        set_objects,
    )
    cached_report = _read_unsorted_set_report_cache(cache_path)
    if cached_report is not None:
        return cached_report
    sets = _build_set_records(
        bucket,
        unsorted_prefix,
        set_objects,
        options=_build_unsorted_set_record_options(
            config,
            max_sets=None,
            sidecar_loader=sidecar_loader,
            block_polygons=block_polygons,
            embedded_gps_loader=embedded_gps_loader,
            embedded_gps_batch_loader=embedded_gps_batch_loader,
            extractor_runner=extractor_runner,
            rasterio_reader=rasterio_reader,
        ),
    )
    report = _build_unsorted_intake_report_payload(
        bucket,
        unsorted_prefix,
        config.uri,
        set_objects,
        sets,
    )
    _write_unsorted_set_report_cache(cache_path, report)
    return report


def merge_unsorted_media_intake_reports(
    reports: Sequence[Mapping[str, Any]],
    options: UnsortedIntakeOptions | None = None,
) -> dict[str, Any]:
    """Merge per-set unsorted intake reports into the standard report shape."""

    config = options or UnsortedIntakeOptions()
    bucket, prefix = _parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    return _merge_unsorted_intake_report_payload(
        bucket,
        unsorted_prefix,
        config.uri,
        reports,
    )


def write_unsorted_media_intake_report(
    output_path: str | Path,
    options: UnsortedIntakeOptions | None = None,
) -> Path:
    """Generate and write an unsorted-media intake report."""

    path = Path(output_path)
    report = build_unsorted_media_intake_report(options)
    _write_json(path, report, create_parents=True, sort_keys=True)
    return path


__all__ = [
    "DEFAULT_SORTED_PREFIX",
    "DEFAULT_UNSORTED_MEDIA_URI",
    "UnsortedIntakeOptions",
    "build_unsorted_media_intake_report",
    "build_unsorted_media_intake_report_for_set",
    "discover_unsorted_media_intake_sets",
    "merge_unsorted_media_intake_reports",
    "write_unsorted_media_intake_report",
]
