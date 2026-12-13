"""Own the shared media set inspection settings for sorted and unsorted reports.

``SetRecordOptions`` is the immutable settings record that set-record
construction reads. ``build_media_set_record_options`` builds it from sorted or
unsorted report settings.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from ingestion.media.gps_evidence.embedded import EmbeddedGpsBatchLoader, EmbeddedGpsLoader
from ingestion.media.gps_evidence.embedded_s3 import (
    load_s3_embedded_gps_metadata,
    load_s3_embedded_gps_metadata_batch,
)
from ingestion.media.extractor.recording_config import (
    ExtractorOutputConfig,
    ExtractorRunner,
    RasterioReader,
    build_extractor_output_config,
)
from ingestion.media.media_report_content_options import (
    MediaReportContentOptions as _MediaReportContentOptions,
)
from ingestion.contracts.metadata_file_contracts import SidecarLoader
from ingestion.storage.s3_text_objects import load_s3_text_object
from ingestion.catalog.live.spatial_boundary_source import (
    SpatialBoundarySnapshot,
    load_spatial_boundary_snapshot,
)
from ingestion.spatial.spatial_kml import BlockPolygons, SpatialBoundaryPolygons


@dataclass(frozen=True)
class SetRecordOptions:
    """Settings shared by batch iteration and per-set record construction.

    The immutable payload keeps listing-derived limits and injected extraction
    dependencies identical for every set in one sorted or unsorted report.
    """

    sorted_prefix: str
    sample_limit: int
    max_sets: int | None
    endpoint_url: str | None
    max_sidecar_bytes: int
    parse_sidecar_content: bool
    sidecar_loader: SidecarLoader
    parse_embedded_gps_content: bool
    max_embedded_gps_files_per_set: int
    max_embedded_gps_sets: int
    max_embedded_gps_media_bytes: int
    embedded_gps_max_points: int
    embedded_gps_loader: EmbeddedGpsLoader | None
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None
    embedded_gps_sample_every: int = 1
    skip_embedded_gps_when_sidecar_points: bool = True
    embedded_gps_cache_root: str | None = None
    extractor_output_config: ExtractorOutputConfig | None = None
    extractor_workers: int = 1
    spatial_boundaries: SpatialBoundaryPolygons | None = None
    boundary_source: str | None = None


@dataclass(frozen=True)
class MediaInspectionReaders:
    """Bind optional readers shared by sorted and unsorted media inspection.

    Keep omitted readers unresolved until set inspection starts. An explicit
    single-file GPS reader suppresses the default batch reader. Explicit batch
    readers remain independent of single-file readers.

    Attributes:
        sidecar_loader: Text reader for SRT, MRK, GPX and CSV sidecars.
        embedded_gps_loader: Reader for one media object's embedded GPS.
        embedded_gps_batch_loader: Reader for a batch of media objects.
        extractor_runner: Process runner for external metadata tools.
        rasterio_reader: Rasterio reader for recorded extractor outputs.
    """

    sidecar_loader: SidecarLoader | None = None
    embedded_gps_loader: EmbeddedGpsLoader | None = None
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None
    extractor_runner: ExtractorRunner | None = None
    rasterio_reader: RasterioReader | None = None


class MediaSetRecordOptionsConfig(_MediaReportContentOptions, Protocol):
    """Read-only settings shared by sorted and unsorted set-record construction."""

    @property
    def embedded_gps_cache_root(self) -> str | None: ...

    @property
    def extractor_s3_temp_root(self) -> str | None: ...

    @property
    def max_extractor_input_bytes(self) -> int: ...

    @property
    def extractor_workers(self) -> int: ...

    @property
    def sample_limit(self) -> int: ...

    @property
    def endpoint_url(self) -> str | None: ...


def build_media_set_record_options(
    config: MediaSetRecordOptionsConfig,
    *,
    sorted_prefix: str,
    max_sets: int | None,
    readers: MediaInspectionReaders | None = None,
    block_polygons: BlockPolygons | None = None,
    boundary_snapshot: SpatialBoundarySnapshot | None = None,
) -> SetRecordOptions:
    """Build shared set inspection options without converting report configurations.

    Args:
        config: Sorted or unsorted report settings that affect set record output.
        sorted_prefix: Destination prefix used by set sorting proposals.
        max_sets: Optional set limit for the caller; per-set fan-out passes ``None``.
        readers: Optional sidecar, embedded GPS, extractor and Rasterio readers.
        block_polygons: Preloaded physical-block polygons for tests and local callers.
        boundary_snapshot: Preloaded typed source snapshot shared with cache identity.

    Returns:
        A :class:`SetRecordOptions` payload ready for
        :func:`ingestion.intake.unsorted_intake_sets.build_set_records`.
    """

    readers = readers or MediaInspectionReaders()

    gps_loader = readers.embedded_gps_loader or _embedded_gps_loader(
        config.embedded_gps_sample_every
    )
    gps_batch_loader = readers.embedded_gps_batch_loader
    if gps_batch_loader is None and readers.embedded_gps_loader is None:
        gps_batch_loader = _embedded_gps_batch_loader(config.embedded_gps_sample_every)
    snapshot = boundary_snapshot or load_spatial_boundary_snapshot(
        config.boundary_source,
        block_polygons=block_polygons,
    )
    return SetRecordOptions(
        sorted_prefix=sorted_prefix,
        sample_limit=config.sample_limit,
        max_sets=max_sets,
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        parse_sidecar_content=config.parse_sidecar_content,
        sidecar_loader=readers.sidecar_loader or load_s3_text_object,
        parse_embedded_gps_content=config.parse_embedded_gps_content,
        max_embedded_gps_files_per_set=config.max_embedded_gps_files_per_set,
        max_embedded_gps_sets=config.max_embedded_gps_sets,
        max_embedded_gps_media_bytes=config.max_embedded_gps_media_bytes,
        embedded_gps_max_points=config.embedded_gps_max_points,
        embedded_gps_loader=gps_loader,
        embedded_gps_batch_loader=gps_batch_loader,
        embedded_gps_sample_every=config.embedded_gps_sample_every,
        skip_embedded_gps_when_sidecar_points=config.skip_embedded_gps_when_sidecar_points,
        embedded_gps_cache_root=config.embedded_gps_cache_root,
        extractor_output_config=build_extractor_output_config(
            enabled=config.record_extractor_outputs,
            local_root=config.extractor_local_root,
            max_output_bytes=config.max_extractor_output_bytes,
            runner=readers.extractor_runner,
            rasterio_reader=readers.rasterio_reader,
            s3_temp_root=config.extractor_s3_temp_root,
            max_input_bytes=config.max_extractor_input_bytes,
            endpoint_url=config.endpoint_url,
        ),
        spatial_boundaries=snapshot.polygons if snapshot else None,
        boundary_source=snapshot.source if snapshot else None,
        extractor_workers=config.extractor_workers,
    )


def _embedded_gps_loader(sample_every: int) -> EmbeddedGpsLoader:
    """Return an S3 embedded GPS loader using the configured sampling interval."""

    def _load(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> Mapping[str, Any]:
        """Load one object's embedded GPS at the bound sampling interval."""

        return load_s3_embedded_gps_metadata(
            bucket,
            key,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        )

    return _load


def _embedded_gps_batch_loader(
    sample_every: int,
) -> EmbeddedGpsBatchLoader:
    """Return an S3 embedded GPS batch loader using the configured sample cadence."""

    def _load(
        bucket: str,
        keys: Sequence[str],
        endpoint_url: str | None,
        max_points: int,
    ) -> Mapping[str, Mapping[str, Any]]:
        """Load a batch of objects' embedded GPS at the bound sampling interval."""

        return load_s3_embedded_gps_metadata_batch(
            bucket,
            keys,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        )

    return _load
