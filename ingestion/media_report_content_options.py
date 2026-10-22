"""Define shared read-only content settings for media reports and cache identities."""

from typing import Protocol


class MediaReportContentOptions(Protocol):
    """Fields shared by sorted cache, unsorted cache, and shared record option views.

    These settings control boundary assignment, sidecar parsing, embedded GPS sampling,
    and recorded extractor output. Consumers add their own fields without making this
    shared view depend on cache locations, inventory limits, or execution transport.
    """

    @property
    def boundary_source(self) -> str | None: ...

    @property
    def embedded_gps_max_points(self) -> int: ...

    @property
    def embedded_gps_sample_every(self) -> int: ...

    @property
    def extractor_local_root(self) -> str | None: ...

    @property
    def max_embedded_gps_files_per_set(self) -> int: ...

    @property
    def max_embedded_gps_media_bytes(self) -> int: ...

    @property
    def max_embedded_gps_sets(self) -> int: ...

    @property
    def max_extractor_output_bytes(self) -> int: ...

    @property
    def max_sidecar_bytes(self) -> int: ...

    @property
    def parse_embedded_gps_content(self) -> bool: ...

    @property
    def parse_sidecar_content(self) -> bool: ...

    @property
    def record_extractor_outputs(self) -> bool: ...

    @property
    def skip_embedded_gps_when_sidecar_points(self) -> bool: ...


def media_report_content_identity(
    options: MediaReportContentOptions, *, boundary_revision: str | None
) -> dict[str, str | int | bool | None]:
    """Project extraction settings shared by sorted and unsorted cache identities.

    Cache owners retain inventory fields, workflow-specific settings, schemas, and
    hash algorithms. Read values on each call so cache reads and writes reflect
    the same current configuration as before.

    Args:
        options: Current read-only report content settings.
        boundary_revision: Revision of the boundary snapshot used for inspection.

    Returns:
        Stable JSON fields that describe shared report content choices.
    """
    return {
        "boundary_source": options.boundary_source,
        "embedded_gps_max_points": options.embedded_gps_max_points,
        "embedded_gps_sample_every": options.embedded_gps_sample_every,
        "extractor_local_root": options.extractor_local_root,
        "max_embedded_gps_files_per_set": options.max_embedded_gps_files_per_set,
        "max_embedded_gps_media_bytes": options.max_embedded_gps_media_bytes,
        "max_embedded_gps_sets": options.max_embedded_gps_sets,
        "max_extractor_output_bytes": options.max_extractor_output_bytes,
        "max_sidecar_bytes": options.max_sidecar_bytes,
        "parse_embedded_gps_content": options.parse_embedded_gps_content,
        "parse_sidecar_content": options.parse_sidecar_content,
        "record_extractor_outputs": options.record_extractor_outputs,
        "skip_embedded_gps_when_sidecar_points": options.skip_embedded_gps_when_sidecar_points,
        "boundary_revision": boundary_revision,
    }


__all__ = ["MediaReportContentOptions", "media_report_content_identity"]
