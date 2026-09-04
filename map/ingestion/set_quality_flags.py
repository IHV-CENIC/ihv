"""Add conservative no-GPS, tiny-capture, and continuation flags to sets."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from map.ingestion.filename_metadata import filename_metadata_timestamp
from map.ingestion.spatial_capture_boundary_policy import UAV_SOURCE_TOKENS
from scripts.json_helpers import mapping_or_empty as _mapping

TINY_DRONE_STILL_MAX_CAPTURE_COUNT = 2
TINY_DRONE_STILL_MAX_GPS_POINT_COUNT = 2
TINY_DRONE_VIDEO_MAX_GPS_POINT_COUNT = 60
TINY_VIDEO_MAX_DURATION_SECONDS = 60.0


def annotate_set_quality_flags(
    sets: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return set copies with conservative quality flags and evidence.

    ``tiny`` is intentionally conservative: at most two GPS-backed UAV still capture groups,
    or a video with a parsed duration under one minute. When duration is unavailable, drone
    video alone may use a 60-sample GPS cutoff (roughly two seconds for DJI subtitles).
    Route-continuation members are flagged separately and exempt from ``tiny``.

    Args:
        sets: Report set records after grouping and cross-set relation analysis.

    Returns:
        Copied records with ``set_flags`` and ``set_quality`` fields.
    """

    return [_annotate_set(record) for record in sets]


def quality_fields_for_set(
    record: Mapping[str, Any],
    *,
    files: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return quality fields for one set, optionally using separately owned files."""

    extracted = _mapping(record.get("extracted_metadata"))
    gps_point_count = _raw_gps_point_count(extracted)
    member_files = (
        list(files)
        if files is not None
        else [item for item in record.get("files") or [] if isinstance(item, Mapping)]
    )
    primary_capture_count = _primary_capture_count(member_files)
    if primary_capture_count is None:
        previous_count = _mapping(record.get("set_quality")).get("primary_capture_count")
        primary_capture_count = int(previous_count) if previous_count is not None else None
    video_duration_seconds = _video_duration_seconds(member_files)
    if video_duration_seconds is None:
        video_duration_seconds = _float_or_none(
            _mapping(record.get("set_quality")).get("video_duration_seconds")
        )
    has_video = any(
        str(item.get("media_kind") or "") == "video" for item in member_files
    ) or bool(_mapping(record.get("set_quality")).get("has_video"))
    flags: list[str] = []
    if gps_point_count == 0:
        flags.append("no_gps")
    continuation = bool(extracted.get("route_continuation_candidates"))
    if continuation:
        flags.append("route_continuation")
    tiny_reason = _tiny_reason(
        record,
        source=_source(record),
        gps_point_count=gps_point_count,
        primary_capture_count=primary_capture_count,
        continuation=continuation,
        has_video=has_video,
        video_duration_seconds=video_duration_seconds,
    )
    if tiny_reason:
        flags.append("tiny")
    quality = {
        "gps_point_count": gps_point_count,
        "primary_capture_count": primary_capture_count,
        "has_video": has_video,
        "video_duration_seconds": video_duration_seconds,
        "tiny_reason": tiny_reason,
        "tiny_thresholds": {
            "still_max_capture_count": TINY_DRONE_STILL_MAX_CAPTURE_COUNT,
            "still_max_gps_point_count": TINY_DRONE_STILL_MAX_GPS_POINT_COUNT,
            "video_max_gps_point_count": TINY_DRONE_VIDEO_MAX_GPS_POINT_COUNT,
            "video_max_duration_seconds": TINY_VIDEO_MAX_DURATION_SECONDS,
        },
    }
    return {"set_flags": flags, "set_quality": quality}


def _annotate_set(record: Mapping[str, Any]) -> dict[str, Any]:
    """Annotate one copied record and block isolated sorting of tiny captures."""

    item = deepcopy(dict(record))
    item.update(quality_fields_for_set(item))
    if "tiny" in item["set_flags"]:
        _require_tiny_review(item)
    return item


def _tiny_reason(
    record: Mapping[str, Any],
    *,
    source: str,
    gps_point_count: int,
    primary_capture_count: int | None,
    continuation: bool,
    has_video: bool,
    video_duration_seconds: float | None,
) -> str | None:
    """Return a tiny-capture reason only when the conservative cutoff is met."""

    if continuation or primary_capture_count is None:
        return None
    asset_class = str(
        _mapping(record.get("classification")).get("asset_class")
        or record.get("asset_class")
        or ""
    )
    if has_video and (
        video_duration_seconds is not None
        and video_duration_seconds < TINY_VIDEO_MAX_DURATION_SECONDS
    ):
        return f"video duration is only {video_duration_seconds:.3f} seconds"
    is_uav = source in UAV_SOURCE_TOKENS
    if (
        is_uav
        and asset_class in {"drone_multispectral", "drone_rgb_image"}
        and gps_point_count > 0
    ):
        if (
            primary_capture_count <= TINY_DRONE_STILL_MAX_CAPTURE_COUNT
            and gps_point_count <= TINY_DRONE_STILL_MAX_GPS_POINT_COUNT
        ):
            return (
                f"drone still set has only {primary_capture_count} capture group(s) and "
                f"{gps_point_count} GPS point(s)"
            )
        return None
    if is_uav and asset_class == "drone_rgb_video" and video_duration_seconds is None:
        if (
            primary_capture_count == 1
            and gps_point_count <= TINY_DRONE_VIDEO_MAX_GPS_POINT_COUNT
        ):
            return (
                f"drone video set has only {gps_point_count} GPS samples; "
                "the conservative cutoff represents about two seconds"
            )
    return None


def _source(record: Mapping[str, Any]) -> str:
    """Return the normalized capture source across report projections."""

    extracted = _mapping(record.get("extracted_metadata"))
    path = _mapping(record.get("path_metadata"))
    sorting = _mapping(record.get("sorting_candidate"))
    return (
        str(extracted.get("source") or path.get("source") or sorting.get("source") or "")
        .strip()
        .lower()
    )


def _video_duration_seconds(files: Sequence[Mapping[str, Any]]) -> float | None:
    """Return summed video duration after collapsing same-capture proxy files."""

    durations: dict[tuple[Any, ...], float] = {}
    for index, file_record in enumerate(files):
        if str(file_record.get("media_kind") or "") != "video":
            continue
        duration = _file_video_duration_seconds(file_record)
        if duration is None:
            continue
        identity = _capture_identity(file_record, index)
        durations[identity] = max(duration, durations.get(identity, 0.0))
    return round(sum(durations.values()), 3) if durations else None


def _file_video_duration_seconds(file_record: Mapping[str, Any]) -> float | None:
    """Return embedded or ffprobe duration for one video file."""

    embedded_duration = _float_or_none(
        _mapping(file_record.get("embedded_gps_metadata")).get("duration_seconds")
    )
    if embedded_duration is not None and embedded_duration >= 0:
        return embedded_duration
    for output in file_record.get("extractor_outputs") or []:
        if not isinstance(output, Mapping) or str(output.get("tool") or "") != "ffprobe":
            continue
        duration = _float_or_none(
            _mapping(_mapping(output.get("stdout")).get("format")).get("duration")
        )
        if duration is not None and duration >= 0:
            return duration
    return None


def _float_or_none(value: object) -> float | None:
    """Return a numeric report value or ``None``."""

    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _raw_gps_point_count(extracted: Mapping[str, Any]) -> int:
    """Return the largest raw or grouped GPS count without double-counting projections."""

    counts = [
        int(summary.get("point_count") or 0)
        for key in ("sidecar_gps_summary", "embedded_gps_summary")
        for summary in [_mapping(extracted.get(key))]
    ]
    counts.extend(
        [
            int(_mapping(extracted.get("capture_geometry")).get("point_count") or 0),
            int(_mapping(extracted.get("spatial_assignment")).get("point_count") or 0),
        ]
    )
    return max(counts)


def _primary_capture_count(files: Sequence[Mapping[str, Any]]) -> int | None:
    """Count capture groups while collapsing same-time multispectral bands."""

    primary = [item for item in files if _is_primary_media_file(item)]
    if not primary:
        return None
    identities = {_capture_identity(item, index) for index, item in enumerate(primary)}
    return len(identities)


def _capture_identity(file_record: Mapping[str, Any], fallback_index: int) -> tuple[Any, ...]:
    """Return a timestamp/point capture identity or a unique fallback."""

    metadata = _mapping(file_record.get("filename_metadata"))
    timestamp = filename_metadata_timestamp(metadata)
    point_index = metadata.get("point_index")
    if timestamp:
        return (timestamp, point_index)
    file_name = str(file_record.get("file_name") or file_record.get("key") or "")
    return (file_name, fallback_index)


def _is_primary_media_file(file_record: Mapping[str, Any]) -> bool:
    """Return whether a file is captured media rather than a sidecar."""

    return str(file_record.get("role") or "") != "sidecar" and str(
        file_record.get("media_kind") or ""
    ) in {"image", "raster", "video"}


def _require_tiny_review(record: dict[str, Any]) -> None:
    """Keep a tiny set separate by preventing automatic sorting."""

    candidate = record.get("sorting_candidate")
    if not isinstance(candidate, Mapping):
        return
    sorting = dict(candidate)
    sorting["status"] = "needs_review"
    reason = str(_mapping(record.get("set_quality")).get("tiny_reason") or "tiny capture")
    reasons = [str(value) for value in sorting.get("reasons") or []]
    if reason not in reasons:
        reasons.append(reason)
    sorting["reasons"] = reasons
    record["sorting_candidate"] = sorting


__all__ = [
    "TINY_DRONE_STILL_MAX_CAPTURE_COUNT",
    "TINY_DRONE_STILL_MAX_GPS_POINT_COUNT",
    "TINY_DRONE_VIDEO_MAX_GPS_POINT_COUNT",
    "TINY_VIDEO_MAX_DURATION_SECONDS",
    "annotate_set_quality_flags",
    "quality_fields_for_set",
]
