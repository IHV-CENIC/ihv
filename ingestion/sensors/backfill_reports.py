"""Build and validate sensor-history backfill reports."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from common.values.time_helpers import utc_now_iso


SCHEMA_VERSION = 1
SOURCE_DESCRIPTION = "InfluxDB after verified ThingsBoard-to-Influx reconciliation"
THINGSBOARD_RECONCILIATION_REPORT = (
    "tmp/tasks/sensors/chirpstack/evidence/thingsboard-fleet-influx-backfill.json"
)


def build_window_report(
    *,
    start: str,
    stop: str,
    uplink_count: int,
    payload_count: int,
    reused_existing_rows: bool,
    refreshed_existing_rows: bool,
) -> dict[str, object]:
    """Build one bounded backfill-window report.

    Args:
        start: Inclusive RFC 3339 window boundary.
        stop: Exclusive RFC 3339 window boundary.
        uplink_count: Source uplinks found in the window.
        payload_count: Uplinks containing a decoded payload object.
        reused_existing_rows: Whether a count-matched persisted window was reused.
        refreshed_existing_rows: Whether existing rows were explicitly refreshed.

    Returns:
        The credential-free window report.
    """

    return {
        "start": start,
        "stop": stop,
        "uplinks": uplink_count,
        "uplinks_with_payload": payload_count,
        "uplinks_without_decoded_payload": uplink_count - payload_count,
        "reused_existing_rows": reused_existing_rows,
        "refreshed_existing_rows": refreshed_existing_rows,
    }


def persistence_metadata(
    *,
    persisted_uplink_count: int | None,
    distinct_device_count: int | None,
    earliest: datetime | None,
    latest: datetime | None,
) -> dict[str, object]:
    """Project verified PostgreSQL range metadata into report fields.

    Args:
        persisted_uplink_count: Number of persisted uplinks, or ``None`` for a dry run.
        distinct_device_count: Number of persisted devices, or ``None`` for a dry run.
        earliest: Earliest persisted observation in the range.
        latest: Latest persisted observation in the range.

    Returns:
        Canonical persistence fields shared by producer and merger reports.
    """

    return {
        "persisted_uplink_count": persisted_uplink_count,
        "distinct_device_count": distinct_device_count,
        "persisted_earliest": earliest.isoformat() if earliest else None,
        "persisted_latest": latest.isoformat() if latest else None,
    }


def build_backfill_report(
    *,
    apply: bool,
    refresh_existing: bool,
    window_start: str,
    window_end: str,
    device_name: str | None,
    uplink_count: int,
    payload_count: int,
    persisted_uplink_count: int | None,
    distinct_device_count: int | None,
    persisted_earliest: datetime | None,
    persisted_latest: datetime | None,
    windows: Sequence[Mapping[str, object]],
) -> dict[str, object]:
    """Build the canonical report emitted by one backfill command.

    Args:
        apply: Whether the command persisted the planned uplinks.
        refresh_existing: Whether matching persisted windows were reread.
        window_start: Inclusive RFC 3339 report boundary.
        window_end: Exclusive RFC 3339 report boundary.
        device_name: Optional exact device scope.
        uplink_count: Total source uplinks across the range.
        payload_count: Uplinks containing decoded payload objects.
        persisted_uplink_count: Verified PostgreSQL total, or ``None`` for a dry run.
        distinct_device_count: Verified PostgreSQL device total, or ``None`` for a dry run.
        persisted_earliest: Earliest persisted observation in the range.
        persisted_latest: Latest persisted observation in the range.
        windows: Ordered bounded-window reports.

    Returns:
        The credential-free schema-v1 backfill report.
    """

    report: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "recorded_at": utc_now_iso(),
        "apply": apply,
        "refresh_existing": refresh_existing,
        "window_start": window_start,
        "window_end": window_end,
        "source": SOURCE_DESCRIPTION,
        "device_name": device_name,
        "thingsboard_reconciliation_report": THINGSBOARD_RECONCILIATION_REPORT,
        "uplink_count": uplink_count,
        "uplinks_with_payload_count": payload_count,
        "uplinks_without_decoded_payload_count": uplink_count - payload_count,
        "windows": [dict(window) for window in windows],
        "credentials_in_report": False,
    }
    report.update(
        persistence_metadata(
            persisted_uplink_count=persisted_uplink_count,
            distinct_device_count=distinct_device_count,
            earliest=persisted_earliest,
            latest=persisted_latest,
        )
    )
    return report


def merge_report_parts(parts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Merge contiguous applied reports after validating their internal counts.

    Args:
        parts: Applied schema-v1 reports covering contiguous ranges.

    Returns:
        A credential-free merged report awaiting full-range persistence metadata.

    Raises:
        ValueError: If a report is unsafe, incomplete, inconsistent, or noncontiguous.
    """

    if not parts:
        raise ValueError("at least one report part is required")
    ordered = sorted(parts, key=lambda part: _required_text(part, "window_start"))
    windows: list[dict[str, Any]] = []
    expected_start = _required_text(ordered[0], "window_start")
    total = 0
    payload_total = 0
    for index, part in enumerate(ordered):
        if part.get("schema_version") != SCHEMA_VERSION or part.get("apply") is not True:
            raise ValueError(f"report part {index + 1} is not an applied schema-v1 report")
        if part.get("credentials_in_report") is not False:
            raise ValueError(f"report part {index + 1} has no credential-safety assertion")
        part_start = _required_text(part, "window_start")
        part_end = _required_text(part, "window_end")
        if part_start != expected_start:
            raise ValueError(
                f"report parts are not contiguous: expected {expected_start}, got {part_start}"
            )
        part_total = _required_count(part, "uplink_count")
        if _required_count(part, "persisted_uplink_count") != part_total:
            raise ValueError(f"report part {index + 1} did not verify its persisted count")
        part_windows = part.get("windows")
        if not isinstance(part_windows, list) or not part_windows:
            raise ValueError(f"report part {index + 1} has no verified windows")
        expected_window_start = part_start
        for window in part_windows:
            if not isinstance(window, Mapping):
                raise ValueError(f"report part {index + 1} contains a non-object window")
            window_start = _required_text(window, "start")
            if window_start != expected_window_start:
                raise ValueError(f"report part {index + 1} windows are not contiguous")
            expected_window_start = _required_text(window, "stop")
        if expected_window_start != part_end:
            raise ValueError(f"report part {index + 1} windows do not reach its end")
        if sum(_required_count(window, "uplinks") for window in part_windows) != part_total:
            raise ValueError(f"report part {index + 1} window counts do not match its total")
        windows.extend(dict(window) for window in part_windows)
        total += part_total
        payload_total += _required_count(part, "uplinks_with_payload_count")
        expected_start = part_end
    return {
        "schema_version": SCHEMA_VERSION,
        "recorded_at": utc_now_iso(),
        "apply": True,
        "window_start": _required_text(ordered[0], "window_start"),
        "window_end": _required_text(ordered[-1], "window_end"),
        "source": SOURCE_DESCRIPTION,
        "thingsboard_reconciliation_report": THINGSBOARD_RECONCILIATION_REPORT,
        "uplink_count": total,
        "uplinks_with_payload_count": payload_total,
        "uplinks_without_decoded_payload_count": total - payload_total,
        "windows": windows,
        "merged_part_count": len(ordered),
        "credentials_in_report": False,
    }


def _required_text(record: Mapping[str, Any], name: str) -> str:
    """Read one required non-empty report field, naming it in the failure."""

    value = record.get(name)
    if not isinstance(value, str) or not value:
        raise ValueError(f"report field {name} must be non-empty text")
    return value


def _required_count(record: Mapping[str, Any], name: str) -> int:
    """Read one required non-negative count, rejecting a boolean in a count field."""

    value = record.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"report field {name} must be a non-negative integer")
    return value


__all__ = [
    "build_backfill_report",
    "build_window_report",
    "merge_report_parts",
    "persistence_metadata",
]
