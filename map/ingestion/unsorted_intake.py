"""Unsorted S3 intake scanning and sorting-candidate planning."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion.embedded_gps import EmbeddedGpsLoader, load_s3_embedded_gps_points
from map.ingestion.extractor_outputs import (
    ExtractorRunner,
    RasterioReader,
    build_extractor_output_config,
)
from map.ingestion.metadata_report import load_s3_text_object
from map.ingestion.metadata_report_files import SidecarLoader
from map.ingestion.s3_scanner import (
    ObjectLister,
    SortedMediaObject,
    parse_s3_uri,
)
from map.ingestion.s3_inventory import list_s3_objects
from map.ingestion.spatial_assignment import BlockPolygons, parse_kml_polygons
from map.ingestion.review_queue import build_unsorted_review_queue, review_queue_summary
from map.ingestion.unsorted_intake_sets import (
    SetRecordOptions,
    build_set_records,
    is_intake_object,
    summarize_intake_sets,
)
from scripts.json_helpers import write_json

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
    objects = [
        SortedMediaObject.from_s3_object(
            bucket=bucket,
            sorted_prefix=unsorted_prefix,
            payload=payload,
        )
        for payload in lister(bucket, unsorted_prefix, config.endpoint_url)
        if is_intake_object(payload)
    ]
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
            embedded_gps_loader=embedded_gps_loader or load_s3_embedded_gps_points,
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


def write_unsorted_media_intake_report(
    output_path: str | Path,
    options: UnsortedIntakeOptions | None = None,
) -> Path:
    """Generate and write an unsorted-media intake report."""

    path = Path(output_path)
    report = build_unsorted_media_intake_report(options)
    write_json(path, report, create_parents=True, sort_keys=True)
    return path
