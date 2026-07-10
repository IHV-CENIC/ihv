"""Build fresh sorted-media metadata reports from S3 object inventory.

Report assembly stays here while scanned-file and sidecar pairing contracts are owned by
``map.ingestion.metadata_report_files``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader,
)
from map.ingestion.extractor_outputs import (
    ExtractorRunner,
    RasterioReader,
    build_extractor_output_config,
)
import map.ingestion.metadata_report_files as metadata_report_files
from map.ingestion.metadata_set_validation import build_sorted_set_validation
from map.ingestion.grouping_helpers import group_items_by_key
from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI,
    ObjectLister,
    SortedMediaObject,
    parse_s3_uri,
)
from map.ingestion.s3_inventory import _is_scannable_object, list_s3_objects
from map.ingestion.s3_text_objects import load_s3_text_object
from map.ingestion.spatial_kml import BlockPolygons, parse_kml_polygons
from map.ingestion.sorted_embedded_gps import sorted_embedded_gps_batch_loader
from map.ingestion.sorted_embedded_gps import sorted_embedded_gps_loader
from map.ingestion.sorted_file_records import (
    SortedFileRecordOptions,
    build_sorted_file_records,
)
from map.ingestion.sorted_metadata_report_payload import (
    merge_sorted_metadata_report_payloads,
    metadata_report_payload,
)
from map.ingestion.sorted_set_metadata import (
    SortedSetMetadataOptions,
    build_sorted_set_metadata_by_parent,
)
from map.ingestion.sorted_set_report_cache import (
    cached_sorted_set_metadata_report,
    write_sorted_set_metadata_report_cache,
)
from scripts.json_helpers import write_json


@dataclass(frozen=True)
class MetadataReportOptions:
    """Options for generating a sorted-media metadata report."""

    uri: str = DEFAULT_SORTED_MEDIA_URI
    endpoint_url: str | None = None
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


def build_sorted_media_metadata_report(
    options: MetadataReportOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: metadata_report_files.SidecarLoader | None = None,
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
    object_lister: ObjectLister | None = None,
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
        for relative_parent, _members in group_items_by_key(
            objects,
            lambda item: metadata_report_files.relative_parent(item.relative_path),
        )
        if relative_parent
    ]


def build_sorted_media_metadata_report_for_set(
    relative_set_path: str,
    options: MetadataReportOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: metadata_report_files.SidecarLoader | None = None,
    embedded_gps_loader: EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> dict[str, Any]:
    """Build a sorted-media metadata report for one set parent path."""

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
        item
        for item in objects
        if metadata_report_files.relative_parent(item.relative_path) == relative_parent
    ]
    cached_report = cached_sorted_set_metadata_report(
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
    write_sorted_set_metadata_report_cache(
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
    """Merge per-set sorted metadata reports into the standard full-report shape."""

    config = options or MetadataReportOptions()
    bucket, sorted_prefix = _sorted_media_source(config)
    return merge_sorted_metadata_report_payloads(
        reports,
        bucket=bucket,
        sorted_prefix=sorted_prefix,
        uri=config.uri,
    )


def _build_sorted_media_metadata_report_from_objects(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    objects: Sequence[SortedMediaObject],
    *,
    sidecar_loader: metadata_report_files.SidecarLoader | None,
    embedded_gps_loader: EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None,
    block_polygons: BlockPolygons | None,
    extractor_runner: ExtractorRunner | None,
    rasterio_reader: RasterioReader | None,
) -> dict[str, Any]:
    """Build the metadata-report payload from already listed sorted objects."""

    files = build_sorted_file_records(
        bucket,
        list(objects),
        options=SortedFileRecordOptions(
            sorted_prefix=sorted_prefix,
            endpoint_url=config.endpoint_url,
            max_sidecar_bytes=config.max_sidecar_bytes,
            parse_sidecar_content=config.parse_sidecar_content,
            sidecar_loader=sidecar_loader or load_s3_text_object,
            extractor_output_config=build_extractor_output_config(
                enabled=config.record_extractor_outputs,
                local_root=config.extractor_local_root,
                max_output_bytes=config.max_extractor_output_bytes,
                runner=extractor_runner,
                rasterio_reader=rasterio_reader,
            ),
        ),
    )
    loaded_block_polygons = block_polygons
    if loaded_block_polygons is None and config.block_kml_dir:
        loaded_block_polygons = parse_kml_polygons(config.block_kml_dir)
    set_metadata_by_parent = build_sorted_set_metadata_by_parent(
        bucket,
        files,
        options=SortedSetMetadataOptions(
            endpoint_url=config.endpoint_url,
            block_polygons=loaded_block_polygons,
            boundary_source=config.block_kml_dir,
            parse_embedded_gps_content=config.parse_embedded_gps_content,
            max_embedded_gps_files_per_set=config.max_embedded_gps_files_per_set,
            max_embedded_gps_sets=config.max_embedded_gps_sets,
            max_embedded_gps_media_bytes=config.max_embedded_gps_media_bytes,
            embedded_gps_max_points=config.embedded_gps_max_points,
            embedded_gps_sample_every=config.embedded_gps_sample_every,
            skip_embedded_gps_when_sidecar_points=(
                config.skip_embedded_gps_when_sidecar_points
            ),
            embedded_gps_cache_root=config.embedded_gps_cache_root,
            embedded_gps_loader=embedded_gps_loader
            or sorted_embedded_gps_loader(config.embedded_gps_sample_every),
            embedded_gps_batch_loader=(
                embedded_gps_batch_loader
                or sorted_embedded_gps_batch_loader(config.embedded_gps_sample_every)
            )
            if embedded_gps_loader is None
            else None,
        ),
    )
    set_validation = build_sorted_set_validation(
        bucket,
        files,
        sorted_prefix=sorted_prefix,
        set_metadata_by_parent=set_metadata_by_parent,
    )
    return metadata_report_payload(
        bucket,
        sorted_prefix,
        config.uri,
        files,
        set_validation,
    )


def _sorted_media_source(config: MetadataReportOptions) -> tuple[str, str]:
    """Return normalized bucket and sorted prefix for metadata-report options."""

    bucket, prefix = parse_s3_uri(config.uri)
    return bucket, prefix.strip("/")


def _listed_sorted_objects(
    bucket: str,
    sorted_prefix: str,
    *,
    options: MetadataReportOptions,
    object_lister: ObjectLister | None,
    list_prefix: str,
) -> list[SortedMediaObject]:
    """List and normalize sorted-media S3 objects under one prefix."""

    lister = object_lister or list_s3_objects
    return [
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, list_prefix, options.endpoint_url)
        if _is_scannable_object(payload)
    ]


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
    write_json(path, report, create_parents=True, sort_keys=True)
    return path
