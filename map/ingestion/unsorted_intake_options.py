"""Define source defaults and immutable options for unsorted media intake."""

from __future__ import annotations

from dataclasses import dataclass as _dataclass


DEFAULT_UNSORTED_MEDIA_URI = "s3://ihv-cenic/IHV_UPLOAD/_unsorted/"
DEFAULT_SORTED_PREFIX = "IHV/SORTED/BLOCKS"


@_dataclass(frozen=True)
class UnsortedIntakeOptions:
    """Configure unsorted upload discovery, extraction, caching, and reporting.

    Attributes:
        uri: S3 URI containing unsorted uploads.
        endpoint_url: Optional S3-compatible endpoint override.
        sorted_prefix: Destination prefix used for sorting candidates.
        sample_limit: Maximum sample records retained per report section.
        max_sets: Optional maximum number of grouped media sets to process.
        max_sidecar_bytes: Maximum sidecar size eligible for content parsing.
        parse_sidecar_content: Whether to parse supported text sidecars.
        block_kml_dir: Optional KML boundary source used for spatial assignment.
        parse_embedded_gps_content: Whether to extract embedded media GPS tracks.
        max_embedded_gps_files_per_set: Per-set embedded-GPS extraction limit.
        max_embedded_gps_sets: Report-wide embedded-GPS set limit.
        max_embedded_gps_media_bytes: Maximum media size eligible for GPS extraction.
        embedded_gps_max_points: Maximum sampled GPS points retained per media file.
        embedded_gps_sample_every: Source-point sampling interval.
        skip_embedded_gps_when_sidecar_points: Whether sidecar points suppress media
            extraction.
        embedded_gps_cache_root: Optional local or S3 embedded-GPS cache root.
        set_report_cache_root: Optional local or S3 per-set report cache root.
        partial_output_root: Optional per-set report output root.
        processed_copy_report_path: Optional copy report used to suppress completed sources.
        record_extractor_outputs: Whether to retain bounded external extractor payloads.
        extractor_local_root: Optional local extractor input root.
        max_extractor_output_bytes: Maximum retained extractor output size.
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


__all__ = ["DEFAULT_SORTED_PREFIX", "DEFAULT_UNSORTED_MEDIA_URI", "UnsortedIntakeOptions"]
