"""Fresh sorted-media metadata reporting from S3 object inventory."""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Iterable, Mapping, Sequence

from map.ingestion.embedded_gps import (
    VIDEO_EXTENSIONS,
    EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader,
    embedded_gps_summary as build_embedded_gps_summary,
    load_s3_embedded_gps_metadata,
    load_s3_embedded_gps_metadata_batch,
    media_supports_embedded_gps,
    normalize_embedded_gps_result,
)
from map.ingestion.extractor_outputs import (
    ExtractorOutputConfig,
    ExtractorRunner,
    RasterioReader,
    build_extractor_output_config,
    extraction_requirements,
    extractor_output_summary,
)
from map.ingestion.dagster_report_writers import (
    ArtifactLocation,
    is_s3_uri,
    join_artifact_uri,
    read_json_report,
    write_json_report,
)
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
from map.ingestion.metadata_set_validation import build_sorted_set_validation
from map.ingestion.grouping_helpers import group_items_by_key
from map.ingestion.s3_scanner import (
    DEFAULT_SORTED_MEDIA_URI,
    ObjectLister,
    SortedMediaObject,
    parse_s3_uri,
)
from map.ingestion.s3_inventory import _aws_cli_base, _is_scannable_object, list_s3_objects
from map.ingestion.split_candidates import build_split_candidate
from map.ingestion.spatial_assignment import assign_points_to_block
from map.ingestion.spatial_geometry import (
    build_capture_geometry,
    build_spatial_record_candidates,
)
from map.ingestion.spatial_kml import BlockPolygons, parse_kml_polygons
from map.ingestion.sorted_paths import parse_sorted_set_path
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.unsorted_intake_metadata import (
    classification as classify_files,
    embedded_gps_points,
    embedded_gps_summary,
    extractor_outputs_summary,
    required_extractor_packages,
    required_tools,
    sidecar_gps_metadata,
    sidecar_gps_points,
    sidecar_gps_summary,
    set_altitude_summary,
)
from map.ingestion.unsorted_intake_sidecar_gps import GPS_SIDECAR_EXTENSIONS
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


@dataclass(frozen=True)
class _FileRecordOptions:
    """Settings shared while building sorted metadata file records."""

    sorted_prefix: str
    endpoint_url: str | None
    max_sidecar_bytes: int
    parse_sidecar_content: bool
    sidecar_loader: SidecarLoader
    extractor_output_config: ExtractorOutputConfig | None


@dataclass(frozen=True)
class _SetMetadataOptions:
    """Settings shared while enriching sorted set records with intake evidence."""

    endpoint_url: str | None
    block_polygons: BlockPolygons | None
    boundary_source: str | None
    parse_embedded_gps_content: bool
    max_embedded_gps_files_per_set: int
    max_embedded_gps_sets: int
    max_embedded_gps_media_bytes: int
    embedded_gps_max_points: int
    embedded_gps_sample_every: int
    skip_embedded_gps_when_sidecar_points: bool
    embedded_gps_cache_root: str | None
    embedded_gps_loader: EmbeddedGpsLoader
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None


def build_sorted_media_metadata_report(
    options: MetadataReportOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: SidecarLoader | None = None,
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
            lambda item: metadata_relative_parent(item.relative_path),
        )
        if relative_parent
    ]


def build_sorted_media_metadata_report_for_set(
    relative_set_path: str,
    options: MetadataReportOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: SidecarLoader | None = None,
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
        if metadata_relative_parent(item.relative_path) == relative_parent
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


def _cached_sorted_set_metadata_report(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    relative_parent: str,
    objects: Sequence[SortedMediaObject],
) -> dict[str, Any] | None:
    """Load a cached per-set report when the object inventory signature matches."""

    cache_path = _sorted_set_report_cache_path(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
    )
    if cache_path is None:
        return None
    if not is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = read_json_report(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    report = payload.get("report")
    return dict(report) if isinstance(report, Mapping) else None


def _write_sorted_set_metadata_report_cache(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    relative_parent: str,
    objects: Sequence[SortedMediaObject],
    report: Mapping[str, Any],
) -> None:
    """Persist one sorted-set report under its inventory/config signature."""

    cache_path = _sorted_set_report_cache_path(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
    )
    if cache_path is None:
        return
    try:
        write_json_report(
            cache_path,
            {
                "report": dict(report),
                "signature": _sorted_set_report_signature_payload(
                    config,
                    bucket,
                    sorted_prefix,
                    relative_parent,
                    objects,
                ),
            },
        )
    except (OSError, RuntimeError):
        return


def _sorted_set_report_cache_path(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    relative_parent: str,
    objects: Sequence[SortedMediaObject],
) -> ArtifactLocation | None:
    """Return the per-set report cache path for the current inventory signature."""

    if not config.set_report_cache_root:
        return None
    signature = _sorted_set_report_signature_payload(
        config,
        bucket,
        sorted_prefix,
        relative_parent,
        objects,
    )
    digest = hashlib.sha256(
        json.dumps(signature, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return join_artifact_uri(config.set_report_cache_root, f"{digest}.json")


def _sorted_set_report_signature_payload(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    relative_parent: str,
    objects: Sequence[SortedMediaObject],
) -> dict[str, Any]:
    """Build the stable cache signature for one sorted-media set report."""

    return {
        "bucket": bucket,
        "objects": [
            {
                "etag": item.etag,
                "key": item.key,
                "size": item.size,
            }
            for item in sorted(objects, key=lambda item: item.key)
        ],
        "options": {
            "block_kml_dir": config.block_kml_dir,
            "embedded_gps_cache_root": config.embedded_gps_cache_root,
            "embedded_gps_max_points": config.embedded_gps_max_points,
            "embedded_gps_sample_every": config.embedded_gps_sample_every,
            "extractor_local_root": config.extractor_local_root,
            "max_embedded_gps_files_per_set": config.max_embedded_gps_files_per_set,
            "max_embedded_gps_media_bytes": config.max_embedded_gps_media_bytes,
            "max_embedded_gps_sets": config.max_embedded_gps_sets,
            "max_extractor_output_bytes": config.max_extractor_output_bytes,
            "max_sidecar_bytes": config.max_sidecar_bytes,
            "parse_embedded_gps_content": config.parse_embedded_gps_content,
            "parse_sidecar_content": config.parse_sidecar_content,
            "record_extractor_outputs": config.record_extractor_outputs,
            "skip_embedded_gps_when_sidecar_points": (
                config.skip_embedded_gps_when_sidecar_points
            ),
        },
        "relative_set_path": relative_parent,
        "sorted_prefix": sorted_prefix,
        "uri": config.uri,
        "version": 2,
    }


def merge_sorted_media_metadata_reports(
    reports: Iterable[Mapping[str, Any]],
    options: MetadataReportOptions | None = None,
) -> dict[str, Any]:
    """Merge per-set sorted metadata reports into the standard full-report shape."""

    config = options or MetadataReportOptions()
    bucket, sorted_prefix = _sorted_media_source(config)
    files = _unique_records_by_string_key(
        (
            dict(file_record)
            for report in reports
            for file_record in report.get("files", [])
            if isinstance(file_record, Mapping)
        ),
        "key",
    )
    set_records = _unique_records_by_string_key(
        (
            dict(set_record)
            for report in reports
            for set_record in dict(report.get("set_validation") or {}).get("sets", [])
            if isinstance(set_record, Mapping)
        ),
        "relative_set_path",
    )
    set_validation = _merged_set_validation(set_records)
    return _metadata_report_payload(
        bucket,
        sorted_prefix,
        config.uri,
        files,
        set_validation,
    )


def _unique_records_by_string_key(
    records: Iterable[Mapping[str, Any]],
    key_name: str,
) -> list[dict[str, Any]]:
    """Return records de-duplicated by a stable string key."""

    by_key: dict[str, dict[str, Any]] = {}
    missing_key: list[dict[str, Any]] = []
    for record in records:
        item = dict(record)
        key = str(item.get(key_name) or "")
        if not key:
            missing_key.append(item)
            continue
        by_key.setdefault(key, item)
    return (
        sorted(by_key.values(), key=lambda item: str(item.get(key_name) or ""))
        + missing_key
    )


def _build_sorted_media_metadata_report_from_objects(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    objects: Sequence[SortedMediaObject],
    *,
    sidecar_loader: SidecarLoader | None,
    embedded_gps_loader: EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None,
    block_polygons: BlockPolygons | None,
    extractor_runner: ExtractorRunner | None,
    rasterio_reader: RasterioReader | None,
) -> dict[str, Any]:
    """Build the metadata-report payload from already listed sorted objects."""

    files = _file_records(
        bucket,
        list(objects),
        options=_FileRecordOptions(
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
    set_metadata_by_parent = _set_metadata_by_parent(
        bucket,
        files,
        options=_SetMetadataOptions(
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
            or _sorted_embedded_gps_loader(config.embedded_gps_sample_every),
            embedded_gps_batch_loader=(
                embedded_gps_batch_loader
                or _sorted_embedded_gps_batch_loader(config.embedded_gps_sample_every)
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
    return _metadata_report_payload(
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


def _metadata_report_payload(
    bucket: str,
    sorted_prefix: str,
    uri: str,
    files: Sequence[dict[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the standard sorted metadata report envelope."""

    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": sorted_prefix,
            "uri": uri,
        },
        "summary": _summary(files, set_validation),
        "set_validation": set_validation,
        "files": files,
    }


def _merged_set_validation(
    set_records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-set validation records from partial reports."""

    review_sets = [item for item in set_records if item.get("status") == "needs_review"]
    categories = [
        str(finding["category"])
        for item in review_sets
        for finding in item.get("findings", [])
        if isinstance(finding, Mapping) and finding.get("category")
    ]
    priorities = [
        str(finding["priority"])
        for item in review_sets
        for finding in item.get("findings", [])
        if isinstance(finding, Mapping) and finding.get("priority")
    ]
    return {
        "set_count": len(set_records),
        "ready_set_count": len(set_records) - len(review_sets),
        "review_needed_set_count": len(review_sets),
        "by_finding_category": sorted_string_counts(categories),
        "by_priority": sorted_string_counts(priorities),
        "sets": [dict(item) for item in set_records],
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
    write_json(path, report, create_parents=True, sort_keys=True)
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

    command = _aws_cli_base(endpoint_url)
    command.extend(["s3", "cp", f"s3://{bucket}/{key}", "-"])
    proc = subprocess.run(command, check=False, capture_output=True)
    if proc.returncode != 0 or len(proc.stdout) > max_bytes:
        return None
    return proc.stdout.decode("utf-8", errors="replace")


def _file_records(
    bucket: str,
    objects: list[SortedMediaObject],
    *,
    options: _FileRecordOptions,
) -> list[dict[str, Any]]:
    """Build normalized report records for all discovered S3 objects.

    Args:
        bucket: Bucket that owns the scanned objects.
        objects: Normalized scanned objects.
        options: Settings shared by each file record.

    Returns:
        Sorted per-file report records.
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
        _file_record(
            bucket,
            item,
            media_keys=media_keys,
            sidecar_keys=sidecar_keys,
            options=options,
        )
        for item in sorted(objects, key=lambda candidate: candidate.key)
    ]


def _file_record(
    bucket: str,
    item: SortedMediaObject,
    *,
    media_keys: set[str],
    sidecar_keys: set[str],
    options: _FileRecordOptions,
) -> dict[str, Any]:
    """Build one normalized metadata record for a scanned object.

    Args:
        bucket: Bucket that owns the scanned object.
        item: Scanned object to describe.
        media_keys: Known media-object keys used for sidecar pairing.
        sidecar_keys: Known sidecar-object keys used for media pairing.
        options: Settings shared by each file record.

    Returns:
        The normalized metadata record for the object.
    """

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


def _set_metadata_by_parent(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    options: _SetMetadataOptions,
) -> dict[str, dict[str, Any]]:
    """Build unsorted-intake-style evidence for each existing sorted set."""

    extracted_by_parent: dict[str, dict[str, Any]] = {}
    embedded_sets_used = 0
    for relative_parent, members in group_items_by_key(
        files, lambda item: str(item["relative_parent"])
    ):
        has_sidecar_points = bool(sidecar_gps_points(members))
        embedded_allowed = options.parse_embedded_gps_content and (
            options.max_embedded_gps_sets <= 0
            or embedded_sets_used < options.max_embedded_gps_sets
        )
        if (
            embedded_allowed
            and options.skip_embedded_gps_when_sidecar_points
            and has_sidecar_points
        ):
            _mark_sorted_embedded_gps_skipped_for_sidecars(
                members,
                sample_every=options.embedded_gps_sample_every,
            )
            embedded_allowed = False
        if embedded_allowed:
            attempted = _add_sorted_embedded_gps_metadata(
                bucket,
                members,
                endpoint_url=options.endpoint_url,
                max_points=options.embedded_gps_max_points,
                max_files=options.max_embedded_gps_files_per_set,
                max_media_bytes=options.max_embedded_gps_media_bytes,
                sample_every=options.embedded_gps_sample_every,
                cache_root=options.embedded_gps_cache_root,
                embedded_gps_loader=options.embedded_gps_loader,
                embedded_gps_batch_loader=options.embedded_gps_batch_loader,
            )
            if attempted > 0:
                embedded_sets_used += 1
        extracted_by_parent[relative_parent] = _sorted_set_extracted_metadata(
            relative_parent,
            members,
            block_polygons=options.block_polygons,
            boundary_source=options.boundary_source,
        )
    return extracted_by_parent


def _mark_sorted_embedded_gps_skipped_for_sidecars(
    files: Sequence[dict[str, Any]],
    *,
    sample_every: int,
) -> None:
    """Record why embedded GPS extraction was skipped for a sidecar-backed set."""

    reason = "skipped embedded GPS extraction because sidecar GPS points are authoritative"
    for item in files:
        extension = str(item.get("extension") or "")
        if item.get("role") != "media" or not media_supports_embedded_gps(extension):
            continue
        is_video = extension.lower() in VIDEO_EXTENSIONS
        item["embedded_gps_metadata"] = {
            **build_embedded_gps_summary([], parsed=False, reason=reason),
            "media_type": "video" if is_video else "image",
            "sample_every": sample_every if is_video else 1,
        }


def _sorted_set_extracted_metadata(
    relative_parent: str,
    files: Sequence[Mapping[str, Any]],
    *,
    block_polygons: BlockPolygons | None,
    boundary_source: str | None,
) -> dict[str, Any]:
    """Build sorted-set evidence using the same primitives as unsorted intake."""

    path_parts = parse_sorted_set_path(relative_parent)
    sidecar_points = sidecar_gps_points(files)
    embedded_points = embedded_gps_points(files)
    spatial_assignment = _spatial_assignment(
        sidecar_points,
        embedded_points,
        block_polygons,
        boundary_source,
    )
    split_candidate = build_split_candidate(
        files,
        block_polygons=block_polygons,
        spatial_assignment=spatial_assignment,
    )
    capture_geometry = build_capture_geometry(sidecar_points, embedded_points)
    sidecar_summary = sidecar_gps_summary(files)
    embedded_summary = embedded_gps_summary(files)
    altitude = (
        set_altitude_summary(files)
        if str(path_parts.source or "").lower() not in {"i360", "insta360"}
        else {}
    )
    metadata: dict[str, Any] = {
        "capture_date": path_parts.capture_date,
        "capture_date_source": "sorted_path" if path_parts.capture_date else None,
        "source": path_parts.source,
        "set_name": path_parts.set_name,
        "extensions": sorted({str(item["extension"]) for item in files}),
        "media_kind_counts": sorted_string_counts(item["media_kind"] for item in files),
        "sidecar_count": sum(1 for item in files if item["role"] == "sidecar"),
        "required_tools": required_tools(files),
        "required_extractor_packages": required_extractor_packages(files),
        "extractor_outputs_summary": extractor_outputs_summary(files),
        "sidecar_gps_summary": sidecar_summary,
        "embedded_gps_summary": embedded_summary,
        "filename_datetime_tokens": sorted(
            {
                str(item["filename_metadata"]["date_token"])
                for item in files
                if item["filename_metadata"].get("date_token")
            }
        ),
        "multispectral_bands": sorted(
            {
                str(item["filename_metadata"]["multispectral_band"])
                for item in files
                if item["filename_metadata"].get("multispectral_band")
            }
        ),
        "classification": classify_files(str(path_parts.source or ""), files),
    }
    if altitude:
        metadata["altitude_summary"] = altitude
    if spatial_assignment is not None:
        metadata["spatial_assignment"] = spatial_assignment
    if split_candidate is not None:
        metadata["split_candidate"] = split_candidate
    if capture_geometry is not None:
        set_id = "-".join(
            part
            for part in (
                path_parts.block_id,
                path_parts.capture_date,
                path_parts.source,
                path_parts.set_name,
            )
            if part
        )
        metadata["capture_geometry"] = capture_geometry
        metadata["spatial_record_candidates"] = build_spatial_record_candidates(
            set_id or relative_parent.replace("/", "-") or "sorted-media-set",
            capture_geometry,
            spatial_assignment,
        )
    metadata["coordinate_summary"] = _coordinate_summary(
        files,
        capture_geometry,
        spatial_assignment,
        sidecar_summary=sidecar_summary,
        embedded_summary=embedded_summary,
        altitude_summary=altitude,
    )
    return metadata


def _add_sorted_embedded_gps_metadata(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    endpoint_url: str | None,
    max_points: int,
    max_files: int,
    max_media_bytes: int,
    sample_every: int,
    cache_root: str | None,
    embedded_gps_loader: EmbeddedGpsLoader,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None,
) -> int:
    """Attach embedded GPS metadata to every eligible sorted media record."""

    eligible = [
        item
        for item in files
        if item.get("role") == "media"
        and media_supports_embedded_gps(str(item.get("extension") or ""))
    ]
    if max_files > 0:
        eligible = eligible[:max_files]
    pending_batch: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for _reuse_key, group in group_items_by_key(eligible, _embedded_gps_reuse_key):
        representative = group[0]
        skip_metadata = _skipped_sorted_embedded_gps_metadata(
            representative,
            max_media_bytes=max_media_bytes,
            sample_every=sample_every,
        )
        if skip_metadata is not None:
            _attach_sorted_embedded_gps_metadata(group, skip_metadata)
            continue
        cached = _cached_sorted_embedded_gps_metadata(cache_root, bucket, representative)
        if cached is not None:
            _attach_sorted_embedded_gps_metadata(group, {**cached, "cache_status": "hit"})
            continue
        if embedded_gps_batch_loader is not None:
            pending_batch.append((representative, group))
            continue
        metadata = _extract_sorted_embedded_gps_metadata(
            bucket,
            representative,
            endpoint_url=endpoint_url,
            max_points=max_points,
            max_media_bytes=max_media_bytes,
            sample_every=sample_every,
            cache_root=cache_root,
            embedded_gps_loader=embedded_gps_loader,
        )
        _attach_sorted_embedded_gps_metadata(group, metadata)
    if pending_batch and embedded_gps_batch_loader is not None:
        metadata_by_key = embedded_gps_batch_loader(
            bucket,
            [str(representative["key"]) for representative, _group in pending_batch],
            endpoint_url,
            max_points,
        )
        for representative, group in pending_batch:
            key = str(representative["key"])
            metadata = _sorted_embedded_gps_metadata_from_points(
                representative,
                metadata_by_key.get(key, []),
                sample_every=sample_every,
            )
            _write_sorted_embedded_gps_cache(cache_root, bucket, representative, metadata)
            if cache_root:
                metadata = {**metadata, "cache_status": "miss"}
            _attach_sorted_embedded_gps_metadata(group, metadata)
    return len(eligible)


def _attach_sorted_embedded_gps_metadata(
    group: Sequence[dict[str, Any]],
    metadata: Mapping[str, Any],
) -> None:
    """Attach representative embedded GPS metadata to a reuse group."""

    representative = group[0]
    representative["embedded_gps_metadata"] = dict(metadata)
    for item in group[1:]:
        item["embedded_gps_metadata"] = {
            **metadata,
            "reuse_reason": "reused embedded GPS extraction from same M3M capture",
            "reused_from_key": representative["key"],
        }


def _extract_sorted_embedded_gps_metadata(
    bucket: str,
    item: Mapping[str, Any],
    *,
    endpoint_url: str | None,
    max_points: int,
    max_media_bytes: int,
    sample_every: int,
    cache_root: str | None,
    embedded_gps_loader: EmbeddedGpsLoader,
) -> dict[str, Any]:
    """Extract or skip embedded GPS metadata for one sorted media record."""

    skipped = _skipped_sorted_embedded_gps_metadata(
        item,
        max_media_bytes=max_media_bytes,
        sample_every=sample_every,
    )
    if skipped is not None:
        return skipped
    cached = _cached_sorted_embedded_gps_metadata(cache_root, bucket, item)
    if cached is not None:
        return {**cached, "cache_status": "hit"}
    result = embedded_gps_loader(
        bucket,
        str(item["key"]),
        endpoint_url,
        max_points,
    )
    metadata = _sorted_embedded_gps_metadata_from_points(
        item,
        result,
        sample_every=sample_every,
    )
    _write_sorted_embedded_gps_cache(cache_root, bucket, item, metadata)
    return {**metadata, "cache_status": "miss"} if cache_root else metadata


def _skipped_sorted_embedded_gps_metadata(
    item: Mapping[str, Any],
    *,
    max_media_bytes: int,
    sample_every: int,
) -> dict[str, Any] | None:
    """Return skip metadata when a media record is too large for extraction."""

    size = int(item.get("size") or 0)
    if max_media_bytes <= 0 or size <= max_media_bytes:
        return None
    return {
        **build_embedded_gps_summary(
            [],
            parsed=False,
            reason=(
                "skipped embedded GPS extraction because media size exceeds "
                "max_embedded_gps_media_bytes"
            ),
        ),
        **_sorted_embedded_gps_media_metadata(item, sample_every=sample_every),
    }


def _sorted_embedded_gps_metadata_from_points(
    item: Mapping[str, Any],
    result: Any,
    *,
    sample_every: int,
) -> dict[str, Any]:
    """Build embedded GPS metadata for extracted points from one media item."""

    payload = normalize_embedded_gps_result(result)
    points = payload["points"]
    altitudes = payload["altitudes"]
    metadata = {
        **build_embedded_gps_summary(
            points,
            parsed=True,
            reason=None if points or altitudes else "no embedded GPS points extracted",
            altitudes=altitudes,
        ),
        **_sorted_embedded_gps_media_metadata(item, sample_every=sample_every),
    }
    return metadata


def _sorted_embedded_gps_media_metadata(
    item: Mapping[str, Any],
    *,
    sample_every: int,
) -> dict[str, Any]:
    """Return media-type fields for embedded GPS metadata."""

    extension = str(item.get("extension") or "")
    is_video = extension.lower() in VIDEO_EXTENSIONS
    return {
        "media_type": "video" if is_video else "image",
        "sample_every": sample_every if is_video else 1,
    }


def _cached_sorted_embedded_gps_metadata(
    cache_root: str | None,
    bucket: str,
    item: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Load cached embedded GPS metadata for one immutable S3 object."""

    if not cache_root:
        return None
    cache_path = _sorted_embedded_gps_cache_path(cache_root, bucket, item)
    if not is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = read_json_report(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    metadata = payload.get("embedded_gps_metadata")
    return dict(metadata) if isinstance(metadata, Mapping) else None


def _write_sorted_embedded_gps_cache(
    cache_root: str | None,
    bucket: str,
    item: Mapping[str, Any],
    metadata: Mapping[str, Any],
) -> None:
    """Persist embedded GPS metadata under a bucket/key/etag/size cache key."""

    if not cache_root:
        return
    cache_path = _sorted_embedded_gps_cache_path(cache_root, bucket, item)
    payload = {
        "bucket": bucket,
        "embedded_gps_metadata": dict(metadata),
        "etag": item.get("etag"),
        "key": item.get("key"),
        "schema_version": 2,
        "size": item.get("size"),
    }
    try:
        write_json_report(cache_path, payload)
    except (OSError, RuntimeError):
        return


def _sorted_embedded_gps_cache_path(
    cache_root: str,
    bucket: str,
    item: Mapping[str, Any],
) -> ArtifactLocation:
    """Return the stable per-object embedded GPS cache file path."""

    key = "\0".join(
        (
            bucket,
            str(item.get("key") or ""),
            str(item.get("etag") or ""),
            str(item.get("size") or ""),
            "schema_version=2",
        )
    )
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return join_artifact_uri(cache_root, f"{digest}.json")


def _embedded_gps_reuse_key(item: Mapping[str, Any]) -> str:
    """Group M3M multispectral bands that share one capture coordinate."""

    relative_path = str(item.get("relative_path") or item.get("key") or "")
    extension = str(item.get("extension") or "").lower()
    if extension not in {".tif", ".tiff"}:
        return relative_path
    path = Path(relative_path)
    normalized_stem = re.sub(r"_MS_(?:G|R|RE|NIR)$", "_MS", path.stem, flags=re.IGNORECASE)
    if normalized_stem == path.stem:
        return relative_path
    return str(path.with_name(f"{normalized_stem}{extension}"))


def _sorted_embedded_gps_loader(sample_every: int) -> EmbeddedGpsLoader:
    """Return a sorted-run loader that keeps every requested video GPS sample."""

    def load_points(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> Mapping[str, Any]:
        return load_s3_embedded_gps_metadata(
            bucket,
            key,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        )

    return load_points


def _sorted_embedded_gps_batch_loader(sample_every: int) -> EmbeddedGpsBatchLoader:
    """Return a sorted-run batch loader for one set's selected media files."""

    def load_points(
        bucket: str,
        keys: Sequence[str],
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, Mapping[str, Any]]:
        return load_s3_embedded_gps_metadata_batch(
            bucket,
            keys,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        )

    return load_points


def _coordinate_summary(
    files: Sequence[Mapping[str, Any]],
    capture_geometry: Mapping[str, Any] | None,
    spatial_assignment: Mapping[str, Any] | None,
    *,
    sidecar_summary: Mapping[str, Any],
    embedded_summary: Mapping[str, Any],
    altitude_summary: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build set-level coordinate details from sidecar and embedded evidence."""

    evidence_files = _gps_evidence_files(files)
    summary: dict[str, Any] = {
        "point_count": int((capture_geometry or {}).get("point_count") or 0),
        "source_point_counts": {
            "embedded_gps": int(embedded_summary.get("point_count") or 0),
            "sidecar_gps": int(sidecar_summary.get("point_count") or 0),
        },
        "source_file_counts": {
            "embedded_gps": int(embedded_summary.get("media_file_count") or 0),
            "sidecar_gps": int(sidecar_summary.get("sidecar_file_count") or 0),
        },
        "files_with_gps_count": sum(
            1 for item in evidence_files if int(item.get("point_count") or 0) > 0
        ),
        "evidence_files": evidence_files,
    }
    if altitude_summary:
        summary["altitude_summary"] = dict(altitude_summary)
    if capture_geometry:
        for key in ("bbox", "geometry_source", "sources"):
            if key in capture_geometry:
                summary[key] = capture_geometry[key]
        if isinstance(capture_geometry.get("capture_path"), Mapping):
            summary["geometry_type"] = "line"
        elif isinstance(capture_geometry.get("point"), Mapping):
            summary["geometry_type"] = "point"
    if spatial_assignment:
        for key in (
            "assignment_confidence",
            "assignment_method",
            "block_counts",
            "block_id",
            "ignored_block_counts",
            "ignored_block_outlier_threshold_ratio",
            "nearest_block",
            "nearest_block_distance_m",
            "suggested_block_id",
            "unmatched_point_count",
        ):
            if key in spatial_assignment:
                summary[key] = spatial_assignment[key]
    return summary


def _gps_evidence_files(files: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return per-file coordinate evidence details for one sorted set."""

    evidence: list[dict[str, Any]] = []
    for item in files:
        for metadata_key, source in (
            ("sidecar_gps_metadata", "sidecar_gps"),
            ("embedded_gps_metadata", "embedded_gps"),
        ):
            metadata = item.get(metadata_key)
            if not isinstance(metadata, Mapping):
                continue
            evidence.append(
                {
                    "extension": item.get("extension"),
                    "file_name": item.get("file_name"),
                    "first_point": metadata.get("first_point"),
                    "last_point": metadata.get("last_point"),
                    "media_kind": item.get("media_kind"),
                    "point_count": int(metadata.get("point_count") or 0),
                    "relative_path": item.get("relative_path"),
                    "source": source,
                }
            )
    return evidence


def _spatial_assignment(
    sidecar_points: Sequence[tuple[float, float]],
    embedded_points: Sequence[tuple[float, float]],
    block_polygons: BlockPolygons | None,
    boundary_source: str | None,
) -> dict[str, object] | None:
    """Assign sorted-set GPS evidence to blocks when boundaries are configured."""

    if block_polygons is None:
        return None
    return assign_points_to_block(
        [*sidecar_points, *embedded_points],
        block_polygons,
        boundary_source=boundary_source,
    )


def _summary(
    files: Sequence[Mapping[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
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
        "extractor_outputs": extractor_output_summary(files),
        "set_validation": {
            "set_count": int(set_validation.get("set_count", 0)),
            "ready_set_count": int(set_validation.get("ready_set_count", 0)),
            "review_needed_set_count": int(set_validation.get("review_needed_set_count", 0)),
            "by_finding_category": dict(set_validation.get("by_finding_category") or {}),
            "by_priority": dict(set_validation.get("by_priority") or {}),
        },
    }
