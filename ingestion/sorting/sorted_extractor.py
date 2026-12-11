"""Selected-set full-media extractor reports for sorted S3 inputs."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ingestion.media.extractor_output_summary import extractor_output_summary
from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.sorting.sorted_metadata_report_options import MetadataReportOptions
from ingestion.storage.s3_media_objects import S3ObjectLister
from ingestion.sorting.sorted_metadata_report_fanout import (
    build_sorted_media_metadata_report_for_set,
)
from ingestion.spatial.spatial_kml import BlockPolygons


def build_selected_sorted_extractor_report(
    selected_set_path: str,
    options: MetadataReportOptions,
    *,
    object_lister: S3ObjectLister | None = None,
    readers: MediaInspectionReaders | None = None,
    block_polygons: BlockPolygons | None = None,
) -> dict[str, Any]:
    """Run the configured extractor stack for one sorted set's source assets only.

    An empty selection writes a safe skipped report. Derivative subtrees are always excluded,
    because they are processor outputs rather than raw inputs for metadata extraction.

    Args:
        selected_set_path: Sorted source set to inspect, or an empty selection to skip.
        options: Inspection settings with bounded source-only extraction.
        object_lister: Optional replacement for source inventory listing.
        readers: Optional sidecar, embedded GPS, extractor and Rasterio readers.
        block_polygons: Optional preloaded polygons for spatial assignment.

    Returns:
        The source-only report with extractor execution and summary fields.
    """

    readers = readers or MediaInspectionReaders()

    selected_set_path = selected_set_path.strip("/")
    if not selected_set_path:
        return {
            "extractor_execution": {
                "apply": bool(options.record_extractor_outputs),
                "status": "skipped",
                "reason": "selected_set_path is required",
            },
            "summary": {
                "extractor_execution": {
                    "selected_set_count": 0,
                    "status": "skipped",
                }
            },
        }
    source_options = replace(options, exclude_derivative_outputs=True)
    report = build_sorted_media_metadata_report_for_set(
        selected_set_path,
        source_options,
        object_lister=object_lister,
        readers=readers,
        block_polygons=block_polygons,
    )
    extractor_summary = extractor_output_summary(report.get("files") or [])
    execution = {
        "apply": bool(source_options.record_extractor_outputs),
        "selected_set_path": selected_set_path,
        "source_only": True,
        "status": "completed",
        "max_extractor_media_files": source_options.max_extractor_media_files,
        "max_extractor_input_bytes": source_options.max_extractor_input_bytes,
        "extractor_outputs": extractor_summary,
    }
    return {
        **report,
        "extractor_execution": execution,
        "summary": {
            **dict(report.get("summary") or {}),
            "extractor_execution": execution,
        },
    }


__all__ = ["build_selected_sorted_extractor_report"]
