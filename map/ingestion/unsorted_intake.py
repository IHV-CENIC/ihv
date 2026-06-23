"""Unsorted S3 intake scanning and sorting-candidate planning."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader,
    load_s3_embedded_gps_metadata,
    load_s3_embedded_gps_metadata_batch,
)
from map.ingestion.extractor_outputs import (
    ExtractorRunner,
    RasterioReader,
    build_extractor_output_config,
)
from map.ingestion.dagster_report_writers import (
    ArtifactLocation,
    is_s3_uri,
    join_artifact_uri,
    read_json_report,
    write_json_report,
)
from map.ingestion.metadata_report import load_s3_text_object
from map.ingestion.metadata_report_files import SidecarLoader
from map.ingestion.s3_scanner import (
    ObjectLister,
    SortedMediaObject,
    parse_s3_uri,
)
from map.ingestion.s3_inventory import list_s3_objects
from map.ingestion.spatial_kml import BlockPolygons, parse_kml_polygons
from map.ingestion.review_queue import build_unsorted_review_queue, review_queue_summary
from map.ingestion.unsorted_intake_sets import (
    SetRecordOptions,
    build_set_records,
    is_intake_object,
    summarize_intake_sets,
    tag_i360_video_segment_groups,
)
from map.ingestion.unsorted_intake_paths import group_path as unsorted_group_path
from scripts.json_helpers import write_json

DEFAULT_UNSORTED_MEDIA_URI = "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"
DEFAULT_SORTED_PREFIX = "IHV_UPLOAD/_sorted_data/BLOCKS"
UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION = 3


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
    record_extractor_outputs: bool = False
    extractor_local_root: str | None = None
    max_extractor_output_bytes: int = 64_000


def build_unsorted_media_intake_report(
    options: UnsortedIntakeOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: SidecarLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    embedded_gps_loader: EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> dict[str, Any]:
    """Build an unsorted-media intake manifest from S3 object inventory."""

    config = options or UnsortedIntakeOptions()
    bucket, prefix = parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    lister = object_lister or list_s3_objects
    loaded_block_polygons = block_polygons
    boundary_source = config.block_kml_dir
    if loaded_block_polygons is None and config.block_kml_dir:
        loaded_block_polygons = parse_kml_polygons(config.block_kml_dir)
        if not loaded_block_polygons:
            loaded_block_polygons = None
    gps_loader = embedded_gps_loader or _unsorted_embedded_gps_loader(
        config.embedded_gps_sample_every
    )
    gps_batch_loader = embedded_gps_batch_loader
    if gps_batch_loader is None and embedded_gps_loader is None:
        gps_batch_loader = _unsorted_embedded_gps_batch_loader(
            config.embedded_gps_sample_every
        )
    objects = _listed_unsorted_objects(bucket, unsorted_prefix, config, lister)
    sets = build_set_records(
        bucket,
        unsorted_prefix,
        objects,
        options=SetRecordOptions(
            sorted_prefix=config.sorted_prefix,
            sample_limit=config.sample_limit,
            max_sets=config.max_sets,
            endpoint_url=config.endpoint_url,
            max_sidecar_bytes=config.max_sidecar_bytes,
            parse_sidecar_content=config.parse_sidecar_content,
            sidecar_loader=sidecar_loader or load_s3_text_object,
            parse_embedded_gps_content=config.parse_embedded_gps_content,
            max_embedded_gps_files_per_set=config.max_embedded_gps_files_per_set,
            max_embedded_gps_sets=config.max_embedded_gps_sets,
            max_embedded_gps_media_bytes=config.max_embedded_gps_media_bytes,
            embedded_gps_max_points=config.embedded_gps_max_points,
            embedded_gps_loader=gps_loader,
            embedded_gps_batch_loader=gps_batch_loader,
            embedded_gps_sample_every=config.embedded_gps_sample_every,
            skip_embedded_gps_when_sidecar_points=(
                config.skip_embedded_gps_when_sidecar_points
            ),
            embedded_gps_cache_root=config.embedded_gps_cache_root,
            extractor_output_config=build_extractor_output_config(
                enabled=config.record_extractor_outputs,
                local_root=config.extractor_local_root,
                max_output_bytes=config.max_extractor_output_bytes,
                runner=extractor_runner,
                rasterio_reader=rasterio_reader,
            ),
            block_polygons=loaded_block_polygons,
            boundary_source=boundary_source,
        ),
    )
    review_queue = build_unsorted_review_queue(sets)
    summary = summarize_intake_sets(objects, sets)
    summary["review_queue"] = review_queue_summary(review_queue)
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": unsorted_prefix,
            "uri": config.uri,
        },
        "summary": summary,
        "review_queue": review_queue,
        "sets": sets,
    }


def discover_unsorted_media_intake_sets(
    options: UnsortedIntakeOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
) -> list[str]:
    """Discover grouped unsorted media set paths without extracting metadata."""

    config = options or UnsortedIntakeOptions()
    bucket, prefix = parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    objects = _listed_unsorted_objects(
        bucket,
        unsorted_prefix,
        config,
        object_lister or list_s3_objects,
    )
    set_paths = sorted({unsorted_group_path(item.relative_path) for item in objects})
    if config.max_sets is not None:
        return set_paths[: config.max_sets]
    return set_paths


def build_unsorted_media_intake_report_for_set(
    relative_set_path: str,
    options: UnsortedIntakeOptions | None = None,
    *,
    object_lister: ObjectLister | None = None,
    sidecar_loader: SidecarLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    embedded_gps_loader: EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> dict[str, Any]:
    """Build an unsorted intake report containing one grouped media set."""

    config = options or UnsortedIntakeOptions()
    bucket, prefix = parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    lister = object_lister or list_s3_objects
    objects = _listed_unsorted_objects(
        bucket,
        _set_listing_prefix(unsorted_prefix, relative_set_path),
        config,
        lister,
        sorted_prefix=unsorted_prefix,
    )
    set_objects = [
        item
        for item in objects
        if unsorted_group_path(item.relative_path) == relative_set_path
    ]
    cache_path = _unsorted_set_report_cache_path(
        config,
        relative_set_path,
        set_objects,
    )
    cached_report = _read_unsorted_set_report_cache(cache_path)
    if cached_report is not None:
        return cached_report
    loaded_block_polygons = block_polygons
    boundary_source = config.block_kml_dir
    if loaded_block_polygons is None and config.block_kml_dir:
        loaded_block_polygons = parse_kml_polygons(config.block_kml_dir)
        if not loaded_block_polygons:
            loaded_block_polygons = None
    gps_loader = embedded_gps_loader or _unsorted_embedded_gps_loader(
        config.embedded_gps_sample_every
    )
    gps_batch_loader = embedded_gps_batch_loader
    if gps_batch_loader is None and embedded_gps_loader is None:
        gps_batch_loader = _unsorted_embedded_gps_batch_loader(
            config.embedded_gps_sample_every
        )
    sets = build_set_records(
        bucket,
        unsorted_prefix,
        set_objects,
        options=SetRecordOptions(
            sorted_prefix=config.sorted_prefix,
            sample_limit=config.sample_limit,
            max_sets=None,
            endpoint_url=config.endpoint_url,
            max_sidecar_bytes=config.max_sidecar_bytes,
            parse_sidecar_content=config.parse_sidecar_content,
            sidecar_loader=sidecar_loader or load_s3_text_object,
            parse_embedded_gps_content=config.parse_embedded_gps_content,
            max_embedded_gps_files_per_set=config.max_embedded_gps_files_per_set,
            max_embedded_gps_sets=config.max_embedded_gps_sets,
            max_embedded_gps_media_bytes=config.max_embedded_gps_media_bytes,
            embedded_gps_max_points=config.embedded_gps_max_points,
            embedded_gps_loader=gps_loader,
            embedded_gps_batch_loader=gps_batch_loader,
            embedded_gps_sample_every=config.embedded_gps_sample_every,
            skip_embedded_gps_when_sidecar_points=(
                config.skip_embedded_gps_when_sidecar_points
            ),
            embedded_gps_cache_root=config.embedded_gps_cache_root,
            extractor_output_config=build_extractor_output_config(
                enabled=config.record_extractor_outputs,
                local_root=config.extractor_local_root,
                max_output_bytes=config.max_extractor_output_bytes,
                runner=extractor_runner,
                rasterio_reader=rasterio_reader,
            ),
            block_polygons=loaded_block_polygons,
            boundary_source=boundary_source,
        ),
    )
    report = _unsorted_intake_report_payload(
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
    bucket, prefix = parse_s3_uri(config.uri)
    unsorted_prefix = prefix.strip("/")
    sets_by_path: dict[str, dict[str, Any]] = {}
    for report in reports:
        for item in report.get("sets", []):
            if isinstance(item, Mapping):
                relative_set_path = str(item.get("relative_set_path") or "")
                if relative_set_path:
                    sets_by_path[relative_set_path] = dict(item)
    sets = tag_i360_video_segment_groups(
        [sets_by_path[key] for key in sorted(sets_by_path)]
    )
    review_queue = build_unsorted_review_queue(sets)
    summary = _summarize_merged_intake_sets(sets)
    summary["review_queue"] = review_queue_summary(review_queue)
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": unsorted_prefix,
            "uri": config.uri,
        },
        "summary": summary,
        "review_queue": review_queue,
        "sets": sets,
    }


def write_unsorted_media_intake_report(
    output_path: str | Path,
    options: UnsortedIntakeOptions | None = None,
) -> Path:
    """Generate and write an unsorted-media intake report."""

    path = Path(output_path)
    report = build_unsorted_media_intake_report(options)
    write_json(path, report, create_parents=True, sort_keys=True)
    return path


def _listed_unsorted_objects(
    bucket: str,
    list_prefix: str,
    config: UnsortedIntakeOptions,
    lister: ObjectLister,
    *,
    sorted_prefix: str | None = None,
) -> list[SortedMediaObject]:
    """List scannable S3 objects under an unsorted prefix."""

    relative_root = (sorted_prefix or list_prefix).strip("/")
    return [
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=relative_root,
            payload=payload,
        )
        for payload in lister(bucket, list_prefix.strip("/"), config.endpoint_url)
        if is_intake_object(payload)
    ]


def _unsorted_intake_report_payload(
    bucket: str,
    unsorted_prefix: str,
    uri: str,
    objects: list[SortedMediaObject],
    sets: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Assemble the standard unsorted intake report shape."""

    review_queue = build_unsorted_review_queue(sets)
    summary = summarize_intake_sets(objects, sets)
    summary["review_queue"] = review_queue_summary(review_queue)
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": unsorted_prefix,
            "uri": uri,
        },
        "summary": summary,
        "review_queue": review_queue,
        "sets": list(sets),
    }


def _summarize_merged_intake_sets(sets: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build top-level counts from merged per-set report records."""

    return {
        "object_count": sum(int(item.get("object_count") or 0) for item in sets),
        "total_size": sum(int(item.get("total_size") or 0) for item in sets),
        "set_count": len(sets),
        "by_sorting_status": _string_counts(
            str((item.get("sorting_candidate") or {}).get("status") or "unknown")
            for item in sets
        ),
        "by_asset_class": _string_counts(
            str((item.get("classification") or {}).get("asset_class") or "unknown")
            for item in sets
        ),
    }


def _string_counts(values: Sequence[str] | Any) -> dict[str, int]:
    """Return deterministic string counts for merged report summaries."""

    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def _set_listing_prefix(unsorted_prefix: str, relative_set_path: str) -> str:
    """Return the narrowest safe S3 prefix to list for one grouped set."""

    parent = Path(relative_set_path.strip("/")).parent
    if str(parent) == ".":
        return unsorted_prefix.strip("/")
    return "/".join(part for part in (unsorted_prefix.strip("/"), str(parent)) if part)


def _unsorted_embedded_gps_loader(sample_every: int) -> EmbeddedGpsLoader:
    """Return an S3 embedded GPS loader using the configured sampling interval."""

    def _load(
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

    return _load


def _unsorted_embedded_gps_batch_loader(
    sample_every: int,
) -> EmbeddedGpsBatchLoader:
    """Return an S3 embedded GPS batch loader using the configured sample cadence."""

    def _load(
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

    return _load


def _unsorted_set_report_cache_path(
    config: UnsortedIntakeOptions,
    relative_set_path: str,
    objects: Sequence[SortedMediaObject],
) -> ArtifactLocation | None:
    """Build a cache path for one per-set unsorted intake report."""

    if not config.set_report_cache_root:
        return None
    payload = {
        "relative_set_path": relative_set_path,
        "objects": [
            {
                "key": item.key,
                "etag": item.etag,
                "size": item.size,
                "last_modified": item.last_modified,
            }
            for item in sorted(objects, key=lambda value: value.key)
        ],
        "options": {
            "sorted_prefix": config.sorted_prefix,
            "sample_limit": config.sample_limit,
            "max_sidecar_bytes": config.max_sidecar_bytes,
            "parse_sidecar_content": config.parse_sidecar_content,
            "block_kml_dir": config.block_kml_dir,
            "parse_embedded_gps_content": config.parse_embedded_gps_content,
            "max_embedded_gps_files_per_set": config.max_embedded_gps_files_per_set,
            "max_embedded_gps_sets": config.max_embedded_gps_sets,
            "max_embedded_gps_media_bytes": config.max_embedded_gps_media_bytes,
            "embedded_gps_max_points": config.embedded_gps_max_points,
            "embedded_gps_sample_every": config.embedded_gps_sample_every,
            "skip_embedded_gps_when_sidecar_points": (
                config.skip_embedded_gps_when_sidecar_points
            ),
            "record_extractor_outputs": config.record_extractor_outputs,
            "extractor_local_root": config.extractor_local_root,
            "max_extractor_output_bytes": config.max_extractor_output_bytes,
        },
        "schema_version": UNSORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
    }
    digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return join_artifact_uri(config.set_report_cache_root, digest[:2], f"{digest}.json")


def _read_unsorted_set_report_cache(
    cache_path: ArtifactLocation | None,
) -> dict[str, Any] | None:
    """Read a cached per-set report if present and valid."""

    if cache_path is None:
        return None
    if not is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = read_json_report(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _write_unsorted_set_report_cache(
    cache_path: ArtifactLocation | None,
    report: Mapping[str, Any],
) -> None:
    """Write one per-set report cache entry on a best-effort basis."""

    if cache_path is None:
        return
    try:
        write_json_report(cache_path, dict(report))
    except (OSError, RuntimeError):
        return
