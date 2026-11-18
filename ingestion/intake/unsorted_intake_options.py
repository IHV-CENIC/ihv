"""Define source defaults and immutable options for unsorted media intake."""

from __future__ import annotations

from dataclasses import dataclass as _dataclass

from ingestion.media.media_inspection_options import (
    MediaInspectionOptions as _MediaInspectionOptions,
)


DEFAULT_UNSORTED_MEDIA_URI = "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"
DEFAULT_SORTED_PREFIX = "IHV/SORTED/BLOCKS"


@_dataclass(frozen=True)
class UnsortedIntakeOptions(_MediaInspectionOptions):
    """Configure unsorted upload discovery, extraction, caching, and reporting.

    Shared media-inspection attributes are inherited from
    :class:`ingestion.media.media_inspection_options.MediaInspectionOptions`.

    Attributes:
        uri: S3 URI containing unsorted uploads.
        endpoint_url: Optional S3-compatible endpoint override.
        sorted_prefix: Destination prefix used for sorting candidates.
        sample_limit: Maximum sample records retained per report section.
        max_sets: Optional maximum number of grouped media sets to process.
        max_sidecar_bytes: Maximum sidecar size eligible for content parsing.
        parse_sidecar_content: Whether to parse supported text sidecars.
        boundary_source: Optional typed boundary source used for spatial assignment.
        partial_output_root: Optional per-set report output root.
        processed_copy_report_path: Optional copy report used to suppress completed sources.
        extractor_s3_temp_root: Optional temporary S3 extractor input root.
        max_extractor_input_bytes: Maximum S3 object size eligible for extraction.
        extractor_workers: Maximum concurrent extractor workers.
    """

    uri: str = DEFAULT_UNSORTED_MEDIA_URI
    endpoint_url: str | None = None
    sorted_prefix: str = DEFAULT_SORTED_PREFIX
    sample_limit: int = 25
    max_sets: int | None = None
    max_sidecar_bytes: int = 64_000
    parse_sidecar_content: bool = False
    boundary_source: str | None = None
    i360_reference_report_path: str | None = None
    partial_output_root: str | None = None
    processed_copy_report_path: str | None = None
    extractor_s3_temp_root: str | None = None
    max_extractor_input_bytes: int = 0
    extractor_workers: int = 1


__all__ = ["DEFAULT_SORTED_PREFIX", "DEFAULT_UNSORTED_MEDIA_URI", "UnsortedIntakeOptions"]
