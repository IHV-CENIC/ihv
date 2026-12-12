"""Build enriched file records for one unsorted-intake capture set.

This owner constructs per-object metadata, attaches deferred extractor output,
and applies sidecar-first embedded-GPS policy. Capture classification, spatial
analysis, and report-envelope assembly live in their respective direct owners.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any, Sequence

from ingestion.media.extractor.recording import (
    attach_extractor_outputs as _attach_extractor_outputs,
)
from ingestion.media.gps_evidence.summary import gps_evidence as _gps_evidence
from ingestion.media.capture.date_scope import (
    same_date_capture_files as _same_date_capture_files,
)
from ingestion.storage.s3_media_objects import S3MediaObject as _S3MediaObject
from ingestion.intake import unsorted_embedded_gps as _unsorted_embedded_gps
from ingestion.intake.unsorted_embedded_gps_records import (
    mark_embedded_gps_skipped_for_sidecars as _mark_embedded_gps_skipped_for_sidecars,
)
from ingestion.intake.unsorted_intake_i360 import (
    annotate_i360_lrv_sidecars as _annotate_i360_lrv_sidecars,
)
from ingestion.intake.unsorted_intake_metadata import file_record as _file_record

if TYPE_CHECKING:
    from ingestion.media.media_set_record_options import SetRecordOptions


def build_set_files(
    bucket: str,
    members: Sequence[_S3MediaObject],
    *,
    relative_set_path: str,
    options: SetRecordOptions,
    parse_embedded_gps_content: bool,
) -> list[dict[str, Any]]:
    """Build enriched file records for one already-grouped capture set.

    Args:
        bucket: S3 bucket that contains the grouped source objects.
        members: Ordered objects belonging to the capture set.
        relative_set_path: Capture root used to exclude another nested date from GPS work.
        options: Shared record settings including extraction and GPS limits.
        parse_embedded_gps_content: Whether this set is within the embedded-GPS budget.

    Returns:
        File records after optional extractor, I360, sidecar, and embedded-GPS enrichment.
    """

    extractor_config = options.extractor_output_config
    defer_extractor_outputs = bool(
        extractor_config is not None
        and extractor_config.enabled
        and options.extractor_workers > 1
    )
    record_extractor_config = (
        replace(extractor_config, enabled=False)
        if defer_extractor_outputs and extractor_config is not None
        else extractor_config
    )
    files = [
        _file_record(
            bucket,
            member,
            endpoint_url=options.endpoint_url,
            max_sidecar_bytes=options.max_sidecar_bytes,
            parse_sidecar_content=options.parse_sidecar_content,
            sidecar_loader=options.sidecar_loader,
            extractor_output_config=record_extractor_config,
        )
        for member in members
    ]
    if defer_extractor_outputs and extractor_config is not None:
        _attach_extractor_outputs(
            bucket,
            files,
            config=extractor_config,
            workers=options.extractor_workers,
        )
    _annotate_i360_lrv_sidecars(files)
    gps_files = _same_date_capture_files(files, relative_set_path)
    sidecar_points = _gps_evidence(gps_files, source="sidecar").points
    if (
        parse_embedded_gps_content
        and options.embedded_gps_loader is not None
        and (not sidecar_points or not options.skip_embedded_gps_when_sidecar_points)
    ):
        _unsorted_embedded_gps.add_embedded_gps_metadata(
            bucket,
            gps_files,
            settings=_unsorted_embedded_gps.UnsortedEmbeddedGpsSettings(
                endpoint_url=options.endpoint_url,
                max_points=options.embedded_gps_max_points,
                max_files=options.max_embedded_gps_files_per_set,
                max_media_bytes=options.max_embedded_gps_media_bytes,
                sample_every=options.embedded_gps_sample_every,
                cache_root=options.embedded_gps_cache_root,
            ),
            embedded_gps_loader=options.embedded_gps_loader,
            embedded_gps_batch_loader=options.embedded_gps_batch_loader,
        )
    elif (
        parse_embedded_gps_content
        and sidecar_points
        and options.skip_embedded_gps_when_sidecar_points
    ):
        _mark_embedded_gps_skipped_for_sidecars(
            gps_files,
            sample_every=options.embedded_gps_sample_every,
        )
    return files


__all__ = ["build_set_files"]
