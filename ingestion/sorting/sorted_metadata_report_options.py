"""Define configuration for sorted-media metadata report operations.

The options are consumed by report orchestration, inventory filtering, current-intake record
adaptation, command-line construction, and Dagster assets. Keeping this immutable contract
outside the report-entrypoint module prevents those owners from depending on orchestration only
to describe configuration.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass

from ingestion.contracts.sorted_media_scan_contracts import (
    DEFAULT_SORTED_MEDIA_URI as _DEFAULT_SORTED_MEDIA_URI,
)
from ingestion.media.media_inspection_options import (
    MediaInspectionOptions as _MediaInspectionOptions,
)


@_dataclass(frozen=True)
class MetadataReportOptions(_MediaInspectionOptions):
    """Configure sorted S3 metadata-report discovery and optional media inspection.

    The default configuration inventories the canonical sorted-media prefix, parses bounded
    text sidecars, and leaves embedded GPS and extractor execution disabled. Cache, extractor,
    and media-limit fields are opt-in so report callers can make expensive work explicit.
    Shared media-inspection attributes are inherited from
    :class:`ingestion.media.media_inspection_options.MediaInspectionOptions`.

    Attributes:
        uri: Sorted-media S3 URI to inventory.
        endpoint_url: Optional S3-compatible endpoint override.
        sample_limit: Maximum number of sample records retained in summaries.
        max_sidecar_bytes: Largest text-sidecar payload to read.
        parse_sidecar_content: Whether parseable text sidecars are inspected.
        boundary_source: Optional typed boundary source for spatial assignment.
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
    boundary_source: str | None = None
    extractor_s3_temp_root: str | None = None
    max_extractor_input_bytes: int = 0
    extractor_workers: int = 1
    exclude_derivative_outputs: bool = True
    max_extractor_media_files: int = 0


__all__ = ["MetadataReportOptions"]
