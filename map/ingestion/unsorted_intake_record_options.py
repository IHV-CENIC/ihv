"""Set-record option wiring for unsorted intake report builders."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from map.ingestion.embedded_gps import EmbeddedGpsBatchLoader, EmbeddedGpsLoader
from map.ingestion.embedded_gps_s3 import (
    load_s3_embedded_gps_metadata,
    load_s3_embedded_gps_metadata_batch,
)
from map.ingestion.extractor_execution_contracts import (
    ExtractorRunner,
    RasterioReader,
)
from map.ingestion.extractor_recording_config import (
    build_extractor_output_config,
)
from map.ingestion.metadata_file_contracts import SidecarLoader
from map.ingestion.s3_text_objects import load_s3_text_object
from map.ingestion.spatial_kml import BlockPolygons, parse_kml_polygons
from map.ingestion.unsorted_intake_sets import SetRecordOptions


class UnsortedSetRecordOptionsConfig(Protocol):
    """Unsorted intake option fields that affect set-record construction."""

    block_kml_dir: str | None
    embedded_gps_cache_root: str | None
    embedded_gps_max_points: int
    embedded_gps_sample_every: int
    extractor_local_root: str | None
    extractor_s3_temp_root: str | None
    max_extractor_input_bytes: int
    extractor_workers: int
    max_embedded_gps_files_per_set: int
    max_embedded_gps_media_bytes: int
    max_embedded_gps_sets: int
    max_extractor_output_bytes: int
    max_sidecar_bytes: int
    parse_embedded_gps_content: bool
    parse_sidecar_content: bool
    record_extractor_outputs: bool
    sample_limit: int
    skip_embedded_gps_when_sidecar_points: bool
    sorted_prefix: str
    endpoint_url: str | None


def build_unsorted_set_record_options(
    config: UnsortedSetRecordOptionsConfig,
    *,
    max_sets: int | None,
    sidecar_loader: SidecarLoader | None = None,
    block_polygons: BlockPolygons | None = None,
    embedded_gps_loader: EmbeddedGpsLoader | None = None,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    extractor_runner: ExtractorRunner | None = None,
    rasterio_reader: RasterioReader | None = None,
) -> SetRecordOptions:
    """Build set-record options shared by full and per-set unsorted reports.

    Args:
        config: Unsorted intake options with the fields that affect set record output.
        max_sets: Optional set limit for the caller; per-set fan-out passes ``None``.
        sidecar_loader: Optional text-object loader used for SRT, MRK, GPX, and CSV sidecars.
        block_polygons: Preloaded block polygons; otherwise ``config.block_kml_dir`` is parsed.
        embedded_gps_loader: Optional single-file embedded GPS loader.
        embedded_gps_batch_loader: Optional batch embedded GPS loader.
        extractor_runner: Optional process runner for external metadata tools.
        rasterio_reader: Optional Rasterio reader used when recording extractor outputs.

    Returns:
        A :class:`SetRecordOptions` payload ready for
        :func:`map.ingestion.unsorted_intake_sets.build_set_records`.
    """

    gps_loader = embedded_gps_loader or _unsorted_embedded_gps_loader(
        config.embedded_gps_sample_every
    )
    gps_batch_loader = embedded_gps_batch_loader
    if gps_batch_loader is None and embedded_gps_loader is None:
        gps_batch_loader = _unsorted_embedded_gps_batch_loader(
            config.embedded_gps_sample_every
        )
    return SetRecordOptions(
        sorted_prefix=config.sorted_prefix,
        sample_limit=config.sample_limit,
        max_sets=max_sets,
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        parse_sidecar_content=config.parse_sidecar_content,
        sidecar_loader=sidecar_loader or load_s3_text_object,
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
            runner=extractor_runner,
            rasterio_reader=rasterio_reader,
            s3_temp_root=config.extractor_s3_temp_root,
            max_input_bytes=config.max_extractor_input_bytes,
            endpoint_url=config.endpoint_url,
        ),
        block_polygons=_loaded_block_polygons(config, block_polygons),
        boundary_source=config.block_kml_dir,
        extractor_workers=config.extractor_workers,
    )


def _loaded_block_polygons(
    config: UnsortedSetRecordOptionsConfig,
    block_polygons: BlockPolygons | None,
) -> BlockPolygons | None:
    """Return caller-provided block polygons or parse the configured KML source."""

    if block_polygons is not None or not config.block_kml_dir:
        return block_polygons
    loaded_block_polygons = parse_kml_polygons(config.block_kml_dir)
    return loaded_block_polygons or None


def _unsorted_embedded_gps_loader(sample_every: int) -> EmbeddedGpsLoader:
    """Return an S3 embedded GPS loader using the configured sampling interval."""

    def _load(
        bucket: str,
        key: str,
        endpoint_url: str | None,
        max_points: int,
    ) -> Mapping[str, Any]:
        return load_s3_embedded_gps_metadata(
            bucket,
            key,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        )

    return _load


def _unsorted_embedded_gps_batch_loader(
    sample_every: int,
) -> EmbeddedGpsBatchLoader:
    """Return an S3 embedded GPS batch loader using the configured sample cadence."""

    def _load(
        bucket: str,
        keys: Sequence[str],
        endpoint_url: str | None,
        max_points: int,
    ) -> dict[str, Mapping[str, Any]]:
        return load_s3_embedded_gps_metadata_batch(
            bucket,
            keys,
            endpoint_url,
            max_points,
            sample_every=sample_every,
        )

    return _load
