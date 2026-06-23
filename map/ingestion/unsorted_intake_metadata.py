"""File metadata, sidecar loading, and classification helpers for unsorted intake."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.classifier import classify_media_signals
from map.ingestion.altitude_metadata import aggregate_altitude_summaries
from map.ingestion.embedded_gps import (
    EmbeddedGpsBatchLoader,
    EmbeddedGpsLoader,
    embedded_gps_summary as build_embedded_gps_summary,
    media_supports_embedded_gps,
    normalize_embedded_gps_result,
)
from map.ingestion.extractor_outputs import (
    ExtractorOutputConfig,
    extraction_requirements,
    extractor_output_summary,
)
from map.ingestion.dagster_report_writers import (
    ArtifactLocation,
    is_s3_uri,
    join_artifact_uri,
    read_json_report,
    write_json_report,
)
from map.ingestion.metadata_report_files import (
    TEXT_SIDECAR_EXTENSIONS,
    SidecarLoader,
    file_role as base_file_role,
    media_kind as base_media_kind,
    scanned_file_record,
)
from map.ingestion.unsorted_intake_sidecar_gps import (
    GPS_SIDECAR_EXTENSIONS,
    build_sidecar_gps_summary,
    parse_sidecar_altitudes_text,
    parse_sidecar_gps_points_text,
)
from map.ingestion.s3_scanner import SortedMediaObject


UNSORTED_MEDIA_EXTENSIONS = frozenset({".lrf"})
UNSORTED_SIDECAR_EXTENSIONS = frozenset({".lrv", ".scr", ".thm"})
MAX_SERIALIZED_GPS_POINTS = 500


def file_record(
    bucket: str,
    item: SortedMediaObject,
    *,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
    extractor_output_config: ExtractorOutputConfig | None = None,
) -> dict[str, Any]:
    """Build the serialized report entry for one unsorted S3 object."""
    extension = Path(item.relative_path).suffix.lower()
    role = file_role(extension)
    requirements = _extraction_requirements(extension, role)
    record = scanned_file_record(
        bucket,
        item,
        extension=extension,
        role=role,
        media_kind_name=media_kind(extension),
        requirements=requirements,
        extractor_output_config=extractor_output_config,
    )
    if role == "sidecar" and extension in GPS_SIDECAR_EXTENSIONS:
        record["sidecar_gps_metadata"] = sidecar_gps_metadata(
            bucket,
            item.key,
            extension,
            endpoint_url,
            max_sidecar_bytes,
            parse_sidecar_content,
            sidecar_loader,
        )
    return record


def required_tools(files: Sequence[Mapping[str, Any]]) -> list[str]:
    """Collect the distinct extractor tool names referenced by file records."""
    return sorted(
        {
            str(requirement["tool"])
            for item in files
            for requirement in item.get("extraction_requirements", [])
        }
    )


def required_extractor_packages(files: Sequence[Mapping[str, Any]]) -> list[str]:
    """Collect non-Python package names required by planned extractors."""
    return sorted(
        {
            str(requirement["package"])
            for item in files
            for requirement in item.get("extraction_requirements", [])
            if requirement.get("package") != "python"
        }
    )


def extractor_outputs_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate recorded extractor outputs across one grouped media set."""

    return extractor_output_summary(files)


def sidecar_gps_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate sidecar GPS parsing results across one grouped media set."""
    gps_records = [
        item["sidecar_gps_metadata"]
        for item in files
        if isinstance(item.get("sidecar_gps_metadata"), Mapping)
    ]
    point_count = sum(int(item.get("point_count") or 0) for item in gps_records)
    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_points = [
        item.get("first_point") for item in parsed_records if item.get("first_point")
    ]
    last_points = [item.get("last_point") for item in parsed_records if item.get("last_point")]
    summary = {
        "sidecar_file_count": len(gps_records),
        "parsed_sidecar_file_count": len(parsed_records),
        "point_count": point_count,
        "first_point": first_points[0] if first_points else None,
        "last_point": last_points[-1] if last_points else None,
    }
    altitude = aggregate_altitude_summaries(
        gps_records,
        altitude_source="sidecar_gps",
    )
    altitude.pop("altitude_source", None)
    summary.update(altitude)
    return summary


def sidecar_gps_points(files: Sequence[Mapping[str, Any]]) -> list[tuple[float, float]]:
    """Collect bounded parsed GPS points from file-level sidecar metadata."""

    return _gps_points_from_metadata(files, "sidecar_gps_metadata")


def embedded_gps_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate embedded media GPS extraction results across one grouped media set."""

    gps_records = [
        item["embedded_gps_metadata"]
        for item in files
        if isinstance(item.get("embedded_gps_metadata"), Mapping)
    ]
    point_count = sum(int(item.get("point_count") or 0) for item in gps_records)
    parsed_records = [item for item in gps_records if item.get("parsed")]
    first_points = [
        item.get("first_point") for item in parsed_records if item.get("first_point")
    ]
    last_points = [item.get("last_point") for item in parsed_records if item.get("last_point")]
    summary = {
        "media_file_count": len(gps_records),
        "parsed_media_file_count": len(parsed_records),
        "point_count": point_count,
        "first_point": first_points[0] if first_points else None,
        "last_point": last_points[-1] if last_points else None,
    }
    altitude = aggregate_altitude_summaries(
        gps_records,
        altitude_source="embedded_gps",
    )
    altitude.pop("altitude_source", None)
    summary.update(altitude)
    return summary


def set_altitude_summary(files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate preferred set-level altitude evidence from sidecars or media."""

    sidecar_records = [
        item["sidecar_gps_metadata"]
        for item in files
        if isinstance(item.get("sidecar_gps_metadata"), Mapping)
    ]
    sidecar_summary = aggregate_altitude_summaries(
        sidecar_records,
        altitude_source="sidecar_gps",
    )
    if sidecar_summary:
        return sidecar_summary
    embedded_records = [
        item["embedded_gps_metadata"]
        for item in files
        if isinstance(item.get("embedded_gps_metadata"), Mapping)
    ]
    return aggregate_altitude_summaries(
        embedded_records,
        altitude_source="embedded_gps",
    )


def embedded_gps_points(files: Sequence[Mapping[str, Any]]) -> list[tuple[float, float]]:
    """Collect bounded parsed GPS points from embedded media metadata."""

    return _gps_points_from_metadata(files, "embedded_gps_metadata")


def add_embedded_gps_metadata(
    bucket: str,
    files: Sequence[dict[str, Any]],
    *,
    endpoint_url: str | None,
    max_points: int,
    max_files: int,
    max_media_bytes: int,
    embedded_gps_loader: EmbeddedGpsLoader,
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None,
    sample_every: int = 1,
    cache_root: str | Path | None = None,
) -> None:
    """Attach embedded GPS metadata to up to ``max_files`` eligible media records."""

    remaining = None if max_files <= 0 else max(0, max_files)
    uncached_items: list[dict[str, Any]] = []
    for item in files:
        if remaining == 0:
            return
        if item.get("role") != "media":
            continue
        extension = str(item.get("extension") or "")
        if not media_supports_embedded_gps(extension):
            continue
        size = int(item.get("size") or 0)
        if max_media_bytes > 0 and size > max_media_bytes:
            item["embedded_gps_metadata"] = build_embedded_gps_summary(
                [],
                parsed=False,
                reason=(
                    "skipped embedded GPS extraction because media size exceeds "
                    "max_embedded_gps_media_bytes"
                ),
            )
            _annotate_embedded_gps_metadata(item["embedded_gps_metadata"], sample_every)
            if remaining is not None:
                remaining -= 1
            continue
        cached_metadata = _cached_embedded_gps_metadata(
            cache_root,
            bucket,
            item,
            max_points=max_points,
            sample_every=sample_every,
        )
        if cached_metadata is not None:
            item["embedded_gps_metadata"] = cached_metadata
            if remaining is not None:
                remaining -= 1
            continue
        uncached_items.append(item)
        if remaining is not None:
            remaining -= 1

    if embedded_gps_batch_loader is not None and len(uncached_items) > 1:
        results = embedded_gps_batch_loader(
            bucket,
            [str(item["key"]) for item in uncached_items],
            endpoint_url,
            max_points,
        )
        for item in uncached_items:
            _attach_embedded_gps_metadata(
                bucket,
                item,
                results.get(str(item["key"]), []),
                cache_root=cache_root,
                max_points=max_points,
                sample_every=sample_every,
            )
        return

    for item in uncached_items:
        points = embedded_gps_loader(bucket, str(item["key"]), endpoint_url, max_points)
        _attach_embedded_gps_metadata(
            bucket,
            item,
            points,
            cache_root=cache_root,
            max_points=max_points,
            sample_every=sample_every,
        )


def mark_embedded_gps_skipped_for_sidecars(
    files: Sequence[dict[str, Any]],
    *,
    sample_every: int = 1,
) -> None:
    """Annotate media files when sidecar GPS made embedded extraction unnecessary."""

    for item in files:
        if item.get("role") != "media":
            continue
        extension = str(item.get("extension") or "")
        if not media_supports_embedded_gps(extension):
            continue
        metadata = build_embedded_gps_summary(
            [],
            parsed=False,
            reason="skipped embedded GPS extraction because sidecar GPS points were parsed",
        )
        _annotate_embedded_gps_metadata(metadata, sample_every)
        item["embedded_gps_metadata"] = metadata


def _attach_embedded_gps_metadata(
    bucket: str,
    item: dict[str, Any],
    result: Any,
    *,
    cache_root: str | Path | None,
    max_points: int,
    sample_every: int,
) -> None:
    """Attach and optionally cache one embedded GPS metadata payload."""

    payload = normalize_embedded_gps_result(result)
    points = payload["points"]
    altitudes = payload["altitudes"]
    metadata = build_embedded_gps_summary(
        points,
        parsed=True,
        reason=None if points or altitudes else "no embedded GPS points extracted",
        altitudes=altitudes,
    )
    _annotate_embedded_gps_metadata(metadata, sample_every)
    item["embedded_gps_metadata"] = metadata
    _write_embedded_gps_cache(
        cache_root,
        bucket,
        item,
        metadata,
        max_points=max_points,
        sample_every=sample_every,
    )


def _annotate_embedded_gps_metadata(metadata: dict[str, Any], sample_every: int) -> None:
    """Record the sampling cadence used by embedded GPS extraction."""

    metadata["sample_every"] = sample_every


def _cached_embedded_gps_metadata(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> dict[str, Any] | None:
    """Read cached embedded GPS metadata for one S3 object when available."""

    cache_path = _embedded_gps_cache_path(
        cache_root,
        bucket,
        item,
        max_points=max_points,
        sample_every=sample_every,
    )
    if cache_path is None:
        return None
    if not is_s3_uri(cache_path) and not Path(cache_path).exists():
        return None
    try:
        payload = read_json_report(cache_path)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    metadata = payload.get("metadata") if isinstance(payload, Mapping) else None
    return dict(metadata) if isinstance(metadata, Mapping) else None


def _write_embedded_gps_cache(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    metadata: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> None:
    """Write one embedded GPS cache entry on a best-effort basis."""

    cache_path = _embedded_gps_cache_path(
        cache_root,
        bucket,
        item,
        max_points=max_points,
        sample_every=sample_every,
    )
    if cache_path is None:
        return
    try:
        write_json_report(cache_path, {"metadata": dict(metadata)})
    except (OSError, RuntimeError):
        return


def _embedded_gps_cache_path(
    cache_root: str | Path | None,
    bucket: str,
    item: Mapping[str, Any],
    *,
    max_points: int,
    sample_every: int,
) -> ArtifactLocation | None:
    """Build a stable cache path for one embedded GPS extraction result."""

    if not cache_root:
        return None
    payload = {
        "bucket": bucket,
        "key": item.get("key"),
        "etag": item.get("etag"),
        "size": item.get("size"),
        "last_modified": item.get("last_modified"),
        "max_points": max_points,
        "sample_every": sample_every,
        "schema_version": 2,
    }
    digest = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return join_artifact_uri(cache_root, "unsorted", digest[:2], f"{digest}.json")


def _gps_points_from_metadata(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
) -> list[tuple[float, float]]:
    """Collect parsed GPS point samples from one metadata key across file records."""

    points: list[tuple[float, float]] = []
    for item in files:
        metadata = item.get(metadata_key)
        if not isinstance(metadata, Mapping):
            continue
        for point in metadata.get("points", []):
            if not isinstance(point, Sequence) or len(point) != 2:
                continue
            try:
                points.append((float(point[0]), float(point[1])))
            except (TypeError, ValueError):
                continue
    return points


def classification(source: str, files: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Classify an unsorted media set from source hints and file extensions."""
    result = classify_media_signals(
        source=source,
        joined_names=" ".join(str(item["file_name"]).lower() for item in files),
        suffixes={str(item["extension"]) for item in files},
        i360_sources={"i360"},
        known_rgb_sources={"m3m", "mini"},
        unknown_reason="could not classify unsorted media set from source or file extensions",
    )
    return {
        "asset_class": result.asset_class,
        "modality": result.modality,
        "confidence": result.confidence,
        "reasons": list(result.reasons),
    }


def date_from_filename_metadata(metadata: Mapping[str, Any]) -> str | None:
    """Convert a filename metadata date token into ``YYYY-MM-DD`` format."""
    token = metadata.get("date_token")
    if token is None:
        return None
    text = str(token)
    return f"{text[:4]}-{text[4:6]}-{text[6:8]}"


def _extraction_requirements(extension: str, role: str) -> list[dict[str, str]]:
    """List the planned metadata extraction steps needed for a file type."""
    return extraction_requirements(extension, role)


def sidecar_gps_metadata(
    bucket: str,
    key: str,
    extension: str,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
) -> dict[str, Any]:
    """Load and summarize GPS hints from a supported text sidecar object."""
    if not parse_sidecar_content:
        return {
            "parsed": False,
            "reason": "sidecar content parsing disabled",
            "point_count": 0,
        }
    if extension not in TEXT_SIDECAR_EXTENSIONS and extension not in GPS_SIDECAR_EXTENSIONS:
        return {
            "parsed": False,
            "reason": "unsupported sidecar text extension",
            "point_count": 0,
        }
    text = sidecar_loader(bucket, key, endpoint_url, max_sidecar_bytes)
    if text is None:
        return {
            "parsed": False,
            "reason": "not loaded or exceeded max_sidecar_bytes",
            "point_count": 0,
        }
    points = parse_sidecar_gps_points_text(text, extension)
    altitudes = parse_sidecar_altitudes_text(text, extension)
    metadata = build_sidecar_gps_summary(
        points,
        parsed=True,
        reason=None,
        altitudes=altitudes,
    )
    if points:
        metadata["points"] = [
            list(point) for point in _sample_gps_points(points, MAX_SERIALIZED_GPS_POINTS)
        ]
    return metadata


def _sample_gps_points(
    points: Sequence[tuple[float, float]],
    max_points: int,
) -> list[tuple[float, float]]:
    """Return a bounded, evenly spaced sample of parsed GPS points."""

    if len(points) <= max_points:
        return list(points)
    if max_points <= 1:
        return [points[0]]
    last_index = len(points) - 1
    return [
        points[round(index * last_index / (max_points - 1))] for index in range(max_points)
    ]


def file_role(extension: str) -> str:
    """Classify an extension as media, sidecar, or other."""
    if extension.lower() == ".lrv":
        return "sidecar"
    return base_file_role(
        extension,
        extra_media_extensions=UNSORTED_MEDIA_EXTENSIONS,
        extra_sidecar_extensions=UNSORTED_SIDECAR_EXTENSIONS,
    )


def media_kind(extension: str) -> str:
    """Map an extension to the broad media kind used in the intake report."""
    if extension.lower() == ".lrv":
        return "sidecar"
    return base_media_kind(
        extension,
        extra_video_extensions=UNSORTED_MEDIA_EXTENSIONS,
    )
