"""Inspect and adapt sorted media into complete metadata reports.

Own the ordered cache snapshot, current-intake inspection, sorted path and sidecar
adaptation, validation and report envelope. Shared inspectors, path parsing,
sidecar transport, coordinates and validation retain independent contracts."""

from __future__ import annotations
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping, Sequence
from ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader as _EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader as _EmbeddedGpsLoader,
    media_supports_embedded_gps as _media_supports_embedded_gps,
)
from ingestion.extractor_execution_contracts import (
    ExtractorRunner as _ExtractorRunner,
    RasterioReader as _RasterioReader,
)
from ingestion.metadata_file_contracts import (
    SidecarLoader as _SidecarLoader,
    TEXT_SIDECAR_EXTENSIONS as _TEXT_SIDECAR_EXTENSIONS,
)
from ingestion.s3_media_objects import S3MediaObject as _S3MediaObject
from ingestion.s3_text_objects import load_s3_text_object as _load_s3_text_object
from ingestion.spatial_boundary_source import (
    SpatialBoundarySnapshot as _SpatialBoundarySnapshot,
)
from ingestion.unsorted_embedded_gps_cache import (
    cached_unsorted_embedded_gps_metadata as _cached_unsorted_embedded_gps_metadata,
)
from ingestion.media_set_record_options import (
    build_media_set_record_options as _build_media_set_record_options,
)
from ingestion.unsorted_intake_sets import build_set_records as _build_set_records
from ingestion.metadata_set_validation import (
    build_sorted_set_validation as _build_sorted_set_validation,
)
from ingestion.sorted_metadata_report_merge import (
    merge_sorted_metadata_report_payloads as _merge_sorted_metadata_report_payloads,
)
from ingestion.metadata_report_files import (
    media_for_sidecar as _media_for_sidecar,
    sidecar_content_metadata as _sidecar_content_metadata,
    sidecars_for_media as _sidecars_for_media,
)
from ingestion.prefixes import sorted_collection_path
from ingestion.sorted_paths import parse_sorted_set_path as _parse_sorted_set_path
from ingestion.sorted_set_metadata_coordinates import coordinate_summary as _coordinate_summary


if TYPE_CHECKING:
    from ingestion.metadata_report_options import MetadataReportOptions


def _annotate_embedded_gps_cache_status(
    records: Sequence[Mapping[str, Any]],
    *,
    config: MetadataReportOptions,
    cached_keys: set[str],
) -> None:
    """Update existing embedded-GPS metadata dictionaries with cache evidence.

    When caching is enabled, select a reused source key before the current file key.
    Mark it as a hit only when it belongs to the cache snapshot taken before inspection.

    Args:
        records: Set records whose nested metadata dictionaries will be updated.
        config: Sorted report settings that enable or disable cache annotations.
        cached_keys: Matching local cache keys captured before this set build.
    """

    if not config.embedded_gps_cache_root:
        return

    for record in records:
        for file_record in record.get("files", []):
            metadata = file_record.get("embedded_gps_metadata")
            if not isinstance(metadata, dict):
                continue
            key = str(metadata.get("reused_from_key") or file_record.get("key") or "")
            metadata["cache_status"] = "hit" if key in cached_keys else "miss"


def _local_cached_embedded_gps_keys(
    config: MetadataReportOptions,
    *,
    bucket: str,
    objects: Sequence[_S3MediaObject],
) -> set[str]:
    """Snapshot matching local cache keys before inspecting the current objects.

    Args:
        config: Cache location and embedded-GPS sampling settings.
        bucket: Bucket that owns the inventory objects.
        objects: Current set inventory used to validate local cache entries.

    Returns:
        Keys with matching local entries for GPS-capable objects. Return an empty
        set when caching is disabled or the cache root uses S3.
    """

    if not config.embedded_gps_cache_root or str(config.embedded_gps_cache_root).startswith(
        "s3:"
    ):
        return set()
    return {
        item.key
        for item in objects
        if _media_supports_embedded_gps(str(Path(item.relative_path).suffix).lower())
        and _cached_unsorted_embedded_gps_metadata(
            config.embedded_gps_cache_root,
            bucket,
            {
                "key": item.key,
                "etag": item.etag,
                "size": item.size,
                "last_modified": item.last_modified,
            },
            max_points=config.embedded_gps_max_points,
            sample_every=config.embedded_gps_sample_every,
        )
        is not None
    }


def build_sorted_metadata_report_from_objects(
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    objects: Sequence[_S3MediaObject],
    *,
    sidecar_loader: _SidecarLoader | None,
    embedded_gps_loader: _EmbeddedGpsLoader | None,
    embedded_gps_batch_loader: _EmbeddedGpsBatchLoader | None,
    boundary_snapshot: _SpatialBoundarySnapshot | None,
    extractor_runner: _ExtractorRunner | None,
    rasterio_reader: _RasterioReader | None,
) -> dict[str, Any]:
    """Build a report payload from already listed sorted objects.

    Sorted validation keeps its path-versus-evidence checks, but set assembly intentionally
    uses the same current intake builder as the unsorted report. This keeps classification,
    sidecar pairing, embedded-GPS handling, split candidates, capture geometry, and I360
    grouping on one runtime path.

    Args:
        config: Sorted metadata report options.
        bucket: Source object bucket.
        sorted_prefix: Normalized sorted-media prefix.
        objects: Already listed sorted-media objects.
        sidecar_loader: Optional text-sidecar loader.
        embedded_gps_loader: Optional single-file embedded-GPS loader.
        embedded_gps_batch_loader: Optional batch embedded-GPS loader.
        boundary_snapshot: Optional typed boundary source snapshot for spatial assignment.
        extractor_runner: Optional external extractor runner.
        rasterio_reader: Optional Rasterio reader.

    Returns:
        Standard sorted metadata report envelope.
    """

    record_options = _build_media_set_record_options(
        config,
        sorted_prefix=sorted_prefix,
        max_sets=None,
        sidecar_loader=sidecar_loader,
        boundary_snapshot=boundary_snapshot,
        embedded_gps_loader=embedded_gps_loader,
        embedded_gps_batch_loader=embedded_gps_batch_loader,
        extractor_runner=extractor_runner,
        rasterio_reader=rasterio_reader,
    )
    cached_keys = _local_cached_embedded_gps_keys(
        config,
        bucket=bucket,
        objects=objects,
    )
    records = _build_set_records(
        bucket,
        sorted_prefix,
        list(objects),
        options=record_options,
    )
    _annotate_embedded_gps_cache_status(
        records,
        config=config,
        cached_keys=cached_keys,
    )
    set_records = [
        _adapt_sorted_set_record_for_validation(
            record,
            config=config,
            bucket=bucket,
            sorted_prefix=sorted_prefix,
            sidecar_loader=sidecar_loader or _load_s3_text_object,
        )
        for record in records
    ]
    files = [
        file_record
        for set_record in set_records
        for file_record in set_record.get("files", [])
    ]
    set_metadata_by_parent = {
        str(set_record["relative_set_path"]): dict(set_record.get("extracted_metadata") or {})
        for set_record in set_records
    }
    set_validation = _build_sorted_set_validation(
        bucket,
        files,
        sorted_prefix=sorted_prefix,
        set_metadata_by_parent=set_metadata_by_parent,
    )
    return _merge_sorted_metadata_report_payloads(
        [{"files": files, "set_validation": set_validation}],
        bucket=bucket,
        sorted_prefix=sorted_prefix,
        uri=config.uri,
    )


def _adapt_sorted_set_record_for_validation(
    record: Mapping[str, Any],
    *,
    config: MetadataReportOptions,
    bucket: str,
    sorted_prefix: str,
    sidecar_loader: _SidecarLoader,
) -> dict[str, Any]:
    """Add sorted path and sidecar metadata to one current-intake set record.

    Args:
        record: Set record produced by the shared unsorted-intake builder.
        config: Sorted metadata report options controlling sidecar parsing.
        bucket: S3 bucket containing the set files.
        sorted_prefix: Prefix used to construct paired object keys.
        sidecar_loader: Loader for parseable text-sidecar content.

    Returns:
        A copied set record enriched for sorted-path validation.
    """

    adapted = dict(record)
    relative_parent = str(record.get("relative_set_path") or "").strip("/")
    path_parts = _parse_sorted_set_path(sorted_collection_path(relative_parent, sorted_prefix))
    path_metadata = {
        "block_id": path_parts.block_id,
        **(
            {"route_boundary_id": path_parts.route_boundary_id}
            if path_parts.route_boundary_id
            else {}
        ),
        "capture_date": path_parts.capture_date,
        "source": path_parts.source,
        "set_name": path_parts.set_name,
        "review_notes": list(path_parts.review_notes),
    }
    source_files = [dict(source_file) for source_file in record.get("files", [])]
    media_keys = {
        str(file_record["key"])
        for file_record in source_files
        if file_record.get("role") == "media"
    }
    sidecar_keys = {
        str(file_record["key"])
        for file_record in source_files
        if file_record.get("role") == "sidecar"
    }
    files: list[dict[str, Any]] = []
    for file_record in source_files:
        file_record["relative_parent"] = relative_parent
        file_record["path_metadata"] = path_metadata
        if file_record.get("role") == "media":
            linked_sidecars = _sidecars_for_media(
                str(file_record["relative_path"]),
                sorted_prefix=sorted_prefix,
                sidecar_keys=sidecar_keys,
            )
            file_record["sidecar_keys"] = _unique_strings(
                [*file_record.get("sidecar_keys", []), *linked_sidecars]
            )
        elif file_record.get("role") == "sidecar":
            file_record["paired_media_keys"] = _media_for_sidecar(
                str(file_record["relative_path"]),
                sorted_prefix=sorted_prefix,
                media_keys=media_keys,
            )
        _add_sorted_text_sidecar_metadata(
            file_record,
            config=config,
            bucket=bucket,
            sidecar_loader=sidecar_loader,
        )
        files.append(file_record)
    adapted["files"] = files
    extracted_metadata = dict(record.get("extracted_metadata") or {})
    extracted_metadata["classification"] = dict(record.get("classification") or {})
    extracted_metadata["coordinate_summary"] = _coordinate_summary(
        files,
        extracted_metadata.get("capture_geometry"),
        extracted_metadata.get("spatial_assignment"),
        sidecar_summary=extracted_metadata.get("sidecar_gps_summary") or {},
        embedded_summary=extracted_metadata.get("embedded_gps_summary") or {},
        altitude_summary=extracted_metadata.get("altitude_summary"),
    )
    adapted["extracted_metadata"] = extracted_metadata
    adapted["set_prefix"] = "/".join(
        part for part in (sorted_prefix.strip("/"), relative_parent) if part
    )
    return adapted


def _unique_strings(values: Sequence[Any]) -> list[str]:
    """Return non-empty strings in first-seen order."""

    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value or "")
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _add_sorted_text_sidecar_metadata(
    file_record: dict[str, Any],
    *,
    config: MetadataReportOptions,
    bucket: str,
    sidecar_loader: _SidecarLoader,
) -> None:
    """Add text-sidecar evidence only for an enabled and admitted sidecar.

    Args:
        file_record: Mutable sorted file record with role, extension, and object key.
        config: Sidecar parsing and byte-limit settings.
        bucket: Source S3 bucket.
        sidecar_loader: Selected text transport used by the shared sidecar parser.
    """

    extension = str(file_record.get("extension") or "")
    if (
        file_record.get("role") != "sidecar"
        or not config.parse_sidecar_content
        or extension not in _TEXT_SIDECAR_EXTENSIONS
    ):
        return
    file_record["sidecar_content_metadata"] = _sidecar_content_metadata(
        bucket=bucket,
        key=str(file_record["key"]),
        endpoint_url=config.endpoint_url,
        max_sidecar_bytes=config.max_sidecar_bytes,
        sidecar_loader=sidecar_loader,
        extension=extension,
    )


__all__ = ["build_sorted_metadata_report_from_objects"]
