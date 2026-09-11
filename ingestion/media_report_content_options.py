"""Define shared read-only content settings for media reports and cache identities."""

from typing import Protocol


class MediaReportContentOptions(Protocol):
    """Fields shared by sorted cache, unsorted cache, and unsorted record option views.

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
