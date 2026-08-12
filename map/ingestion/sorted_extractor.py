"""Selected-set full-media extractor reports for sorted S3 inputs."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from map.ingestion.extractor_execution_contracts import (
    ExtractorRunner,
    RasterioReader,
)
from map.ingestion.extractor_output_summary import extractor_output_summary
from map.ingestion.metadata_file_contracts import SidecarLoader
from map.ingestion.metadata_report_options import MetadataReportOptions
from map.ingestion.s3_media_objects import S3ObjectLister
from map.ingestion.sorted_metadata_report_fanout import (
    build_sorted_media_metadata_report_for_set,
)
from map.ingestion.spatial_kml import BlockPolygons


def build_selected_sorted_extractor_report(
    selected_set_path: str,
    options: MetadataReportOptions,
    *,
    object_lister: S3ObjectLister | None = None,
    sidecar_loader: SidecarLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> dict[str, Any]:
    """Run the configured extractor stack for one sorted set's source assets only.

    An empty selection writes a safe skipped report. Derivative subtrees are always excluded,
    because they are processor outputs rather than raw inputs for metadata extraction.
    """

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
        sidecar_loader=sidecar_loader,
        block_polygons=block_polygons,
        extractor_runner=extractor_runner,
        rasterio_reader=rasterio_reader,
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
