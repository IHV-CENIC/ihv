"""Compare EM500-CO2 device-local history with retained ThingsBoard observations.

This module owns the read-only ThingsBoard projection and pure exact-value matching used by
the live verifier and queued-capture resume workflow. ChirpStack queue and stream lifecycle
remain outside this boundary.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows
from common.io.json_helpers import clone_json_object


MEASUREMENT_KEYS = (
    "data_co2",
    "data_pressure",
    "data_temperature",
    "data_humidity",
)
MAX_TIMESTAMP_DIFFERENCE_MS = 60_000


def _numeric_value(key: str, value: Any) -> int | float:
    """Normalize one ThingsBoard measurement to the Milesight decoder type.

    Args:
        key: Canonical ThingsBoard measurement key.
        value: Raw telemetry value returned by ThingsBoard.

    Returns:
        Integer CO2 value or floating-point environmental measurement.
    """

    return int(value) if key == "data_co2" else float(value)


def recent_complete_observations(
    *,
    session: Any,
    current_device_id: str,
    cutoff: datetime,
) -> list[dict[str, Any]]:
    """Load complete recent measurement bundles in ascending timestamp order.

    Args:
        session: Authenticated ThingsBoard HTTP session.
        current_device_id: ThingsBoard device identifier to query.
        cutoff: Latest safe telemetry timestamp to include.

    Returns:
        Complete four-measurement observations sorted by millisecond timestamp.

    Raises:
        ValueError: If a retained measurement cannot be normalized to its decoder type.
    """

    cutoff_ms = int(cutoff.timestamp() * 1000)
    rows = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=MEASUREMENT_KEYS,
        start_ts=int((cutoff - timedelta(hours=4)).timestamp() * 1000),
        end_ts=cutoff_ms,
        limit=1000,
    )
    by_timestamp: dict[int, dict[str, int | float]] = {}
    for key in MEASUREMENT_KEYS:
        for row in rows.get(key, []):
            timestamp = row.get("ts")
            if isinstance(timestamp, int):
                by_timestamp.setdefault(timestamp, {})[key] = _numeric_value(
                    key, row.get("value")
                )
    return [
        {"ts": timestamp, "values": values}
        for timestamp, values in sorted(by_timestamp.items())
        if set(values) == set(MEASUREMENT_KEYS)
    ]


def select_latest_observation(
    observations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Select the newest complete observation before the safe cutoff.

    Args:
        observations: Complete observations in ascending timestamp order.

    Returns:
        A one-item list containing the newest observation.

    Raises:
        ValueError: If no complete recent observation is available.
    """

    if not observations:
        raise ValueError("No complete recent observation is available")
    return [observations[-1]]


def match_history_records(
    expected: list[dict[str, Any]],
    decoded: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Match identical device records to nearby ThingsBoard arrivals.

    Each decoded record can satisfy at most one expected observation. Exact values are
    required, while timestamps may differ within the device-clock tolerance.

    Args:
        expected: Retained ThingsBoard observation bundles.
        decoded: Device-local history records decoded from ChirpStack events.

    Returns:
        Correlated timestamp evidence in expected-observation order.
    """

    matches: list[dict[str, Any]] = []
    used: set[int] = set()
    for observation in expected:
        candidates = [
            (abs(int(record["ts"]) - int(observation["ts"])), index, record)
            for index, record in enumerate(decoded)
            if index not in used and record.get("values") == observation.get("values")
        ]
        if not candidates:
            continue
        difference, index, record = min(candidates, key=lambda item: item[0])
        if difference > MAX_TIMESTAMP_DIFFERENCE_MS:
            continue
        used.add(index)
        matches.append(
            {
                "thingsboard_timestamp_ms": observation["ts"],
                "device_timestamp_ms": record["ts"],
                "timestamp_difference_ms": difference,
                "values_match": True,
            }
        )
    return matches


def finalize_history_result(result: dict[str, Any]) -> dict[str, Any]:
    """Recompute exact-value verification from one captured probe.

    Args:
        result: Per-device report containing retained expectations and probe evidence.

    Returns:
        A deep-copied report with refreshed matches and verification state.
    """

    finalized = clone_json_object(result)
    probe = finalized.get("probe")
    expected = finalized.get("expected_thingsboard_observations")
    if not isinstance(probe, dict) or not isinstance(expected, list):
        finalized["verified"] = False
        return finalized
    decoded = probe.get("decoded_records")
    if not isinstance(decoded, list):
        finalized["verified"] = False
        return finalized
    matches = match_history_records(expected, decoded)
    finalized["matches"] = matches
    finalized["verified"] = (
        probe.get("stream_status") == "history-received"
        and probe.get("confirmed_acknowledged") is True
        and probe.get("queue_items_after_capture") == 0
        and len(matches) == len(expected)
        and all(item["values_match"] for item in matches)
    )
    return finalized


__all__ = [
    "MAX_TIMESTAMP_DIFFERENCE_MS",
    "MEASUREMENT_KEYS",
    "finalize_history_result",
    "match_history_records",
    "recent_complete_observations",
    "select_latest_observation",
]
