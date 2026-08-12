"""Define configuration for sorted-media metadata report operations.

The options are consumed by report orchestration, inventory filtering, current-intake record
adaptation, command-line construction, and Dagster assets. Keeping this immutable contract
outside the report-entrypoint module prevents those owners from depending on orchestration only
to describe configuration.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass

from map.ingestion.sorted_media_scan_contracts import (
    DEFAULT_SORTED_MEDIA_URI as _DEFAULT_SORTED_MEDIA_URI,
)


@_dataclass(frozen=True)
class MetadataReportOptions:
    """Configure sorted S3 metadata-report discovery and optional media inspection.

    The default configuration inventories the canonical sorted-media prefix, parses bounded
    text sidecars, and leaves embedded GPS and extractor execution disabled. Cache, extractor,
    and media-limit fields are opt-in so report callers can make expensive work explicit.

    Attributes:
        uri: Sorted-media S3 URI to inventory.
        endpoint_url: Optional S3-compatible endpoint override.
        sample_limit: Maximum number of sample records retained in summaries.
        max_sidecar_bytes: Largest text-sidecar payload to read.
        parse_sidecar_content: Whether parseable text sidecars are inspected.
        block_kml_dir: Optional directory of vineyard-block KML geometry.
        parse_embedded_gps_content: Whether eligible media files are inspected for GPS.
        max_embedded_gps_files_per_set: Per-set embedded-GPS file cap; zero disables the cap.
        max_embedded_gps_sets: Maximum sets eligible for embedded-GPS work; zero is unlimited.
        max_embedded_gps_media_bytes: Maximum source-media size to inspect; zero is unlimited.
        embedded_gps_max_points: Maximum serialized GPS points per media file.
        embedded_gps_sample_every: Keep every Nth extracted GPS point.
        skip_embedded_gps_when_sidecar_points: Skip embedded GPS when sidecar GPS was found.
        embedded_gps_cache_root: Optional local or S3 cache for embedded GPS results.
        set_report_cache_root: Optional local or S3 cache for per-set report payloads.
        record_extractor_outputs: Whether bounded extractor outputs are attached to records.
        extractor_local_root: Optional mounted root mirroring S3 object keys.
        max_extractor_output_bytes: Maximum persisted text from each extractor result.
        extractor_s3_temp_root: Optional temporary S3 location used to materialize extractor
            inputs.
        max_extractor_input_bytes: Maximum source-media size passed to an extractor; zero means
            unlimited.
        extractor_workers: Concurrent extractor workers used for an eligible set.
        exclude_derivative_outputs: Whether generated derivative media is omitted from
            discovery.
        max_extractor_media_files: Per-set source-media cap for extractor output recording.
    """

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
    extractor_s3_temp_root: str | None = None
    max_extractor_input_bytes: int = 0
    extractor_workers: int = 1
    exclude_derivative_outputs: bool = True
    max_extractor_media_files: int = 0


__all__ = ["MetadataReportOptions"]
