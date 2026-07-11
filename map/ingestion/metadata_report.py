"""Build fresh sorted-media metadata reports from S3 object inventory.

Report assembly stays here while scanned-file and sidecar pairing contracts are owned by
``map.ingestion.metadata_report_files``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
    media_supports_embedded_gps as _media_supports_embedded_gps,
)
from map.ingestion.extractor_outputs import (
    ExtractorRunner as _ExtractorRunner,
    RasterioReader as _RasterioReader,
)
import map.ingestion.metadata_report_files as _metadata_report_files
from map.ingestion.metadata_set_validation import (
    build_sorted_set_validation as _build_sorted_set_validation,
)
from map.ingestion.grouping_helpers import group_items_by_key as _group_items_by_key
from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI as _DEFAULT_SORTED_MEDIA_URI,
    ObjectLister as _ObjectLister,
    SortedMediaObject as _SortedMediaObject,
    parse_s3_uri as _parse_s3_uri,
)
from map.ingestion.s3_inventory import (
    _is_scannable_object,
    list_s3_objects as _list_s3_objects,
)
from map.ingestion.s3_text_objects import load_s3_text_object as _load_s3_text_object
from map.ingestion.spatial_kml import BlockPolygons as _BlockPolygons
from map.ingestion.sorted_metadata_report_payload import (
    merge_sorted_metadata_report_payloads as _merge_sorted_metadata_report_payloads,
    metadata_report_payload as _metadata_report_payload,
)
from map.ingestion.sorted_set_metadata_coordinates import (
    coordinate_summary as _coordinate_summary,
)
from map.ingestion.sorted_set_report_cache import (
    cached_sorted_set_metadata_report as _cached_sorted_set_metadata_report,
    write_sorted_set_metadata_report_cache as _write_sorted_set_metadata_report_cache,
)
from map.ingestion.unsorted_intake import UnsortedIntakeOptions as _UnsortedIntakeOptions
from map.ingestion.unsorted_intake_record_options import (
    build_unsorted_set_record_options as _build_unsorted_set_record_options,
)
from map.ingestion.unsorted_intake_sets import build_set_records as _build_set_records
from map.ingestion.unsorted_embedded_gps_cache import (
    cached_unsorted_embedded_gps_metadata as _cached_unsorted_embedded_gps_metadata,
)
from map.ingestion.sorted_paths import parse_sorted_set_path as _parse_sorted_set_path
from scripts.json_helpers import write_json as _write_json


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


def build_sorted_media_metadata_report(
    options: MetadataReportOptions | None = None,
    *,
    object_lister: _ObjectLister | None = None,
    sidecar_loader: _metadata_report_files.SidecarLoader | None = None,
    embedded_gps_loader: _EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None = None,
    block_polygons: _BlockPolygons | None = None,
    extractor_runner: _ExtractorRunner | None = None,
    rasterio_reader: _RasterioReader | None = None,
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
            lambda item: _metadata_report_files.relative_parent(item.relative_path),
        )
        if relative_parent
    ]


def build_sorted_media_metadata_report_for_set(
    relative_set_path: str,
    options: MetadataReportOptions | None = None,
    *,
    object_lister: _ObjectLister | None = None,
    sidecar_loader: _metadata_report_files.SidecarLoader | None = None,
    embedded_gps_loader: _EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None = None,
    block_polygons: _BlockPolygons | None = None,
    extractor_runner: _ExtractorRunner | None = None,
    rasterio_reader: _RasterioReader | None = None,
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
        if _metadata_report_files.relative_parent(item.relative_path) == relative_parent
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
    """Merge per-set sorted metadata reports into the standard full-report shape."""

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
    sidecar_loader: _metadata_report_files.SidecarLoader | None,
    embedded_gps_loader: _EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None,
    block_polygons: _BlockPolygons | None,
    extractor_runner: _ExtractorRunner | None,
    rasterio_reader: _RasterioReader | None,
) -> dict[str, Any]:
    """Build the metadata-report payload from already listed sorted objects.

    Sorted validation keeps its path-versus-evidence checks, but set assembly intentionally
    uses the same current intake builder as the unsorted report. This keeps classification,
    sidecar pairing, embedded-GPS handling, split candidates, capture geometry, and I360
    grouping on one runtime path.
    """

    set_records = _build_current_sorted_set_records(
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


def _build_current_sorted_set_records(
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
    """Build sorted set records through the current unsorted intake assembly."""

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
        _adapt_current_set_record_for_sorted_validation(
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


def _adapt_current_set_record_for_sorted_validation(
    record: Mapping[str, Any],
    *,
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    sidecar_loader: _metadata_report_files.SidecarLoader,
) -> dict[str, Any]:
    """Add sorted path metadata to a current unsorted-style set record."""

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
    return [
        _SortedMediaObject.from_s3_object(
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
