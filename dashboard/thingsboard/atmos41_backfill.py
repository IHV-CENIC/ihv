"""Plan and apply missing ATMOS 41 telemetry from retained Dragino raw packets.

The normalizer began producing the full R0! field set after the station had already accumulated
``data_data_sum`` history. This owner decodes those packets, reconciles existing derived
telemetry, and optionally writes only absent values at their original timestamps. CLI concerns
remain in :mod:`dashboard.thingsboard.backfill_atmos41_telemetry`.
"""

from __future__ import annotations

import math
import re
import time
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    session_request,
)


DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
RAW_KEY = "data_data_sum"
BACKFILL_KEYS = (
    "Solar",
    "atmos41Precipitation",
    "Strikes",
    "StrikeDistance",
    "windSpeed",
    "windDirection",
    "gustWindSpeed",
    "airTemperature",
    "vaporPressure",
    "atmosphericPressure",
    "relativeHumidityFraction",
    "relativeHumidity",
    "humiditySensorTemperature",
    "xOrientation",
    "yOrientation",
    "northWindSpeed",
    "eastWindSpeed",
)
LEGACY_RECONCILIATION_KEYS = (
    "Solar",
    "windSpeed",
    "windDirection",
    "airTemperature",
)
ATMOS41_ERROR_CODES = frozenset((-9999.0, -9992.0, -9991.0, -9990.0))
LEGACY_NEAR_TOLERANCE_MS = 10_000
LEGACY_DELAY_TOLERANCE_MS = 10 * 60 * 1000
SIGNED_NUMBER = re.compile(r"[+-](?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def parse_atmos41_r0(raw_response: str) -> dict[str, float] | None:
    """Decode replay target fields from one signed R0! response.

    Args:
        raw_response: Retained Dragino ``data_data_sum`` response containing signed fields.

    Returns:
        Derived telemetry keyed by ThingsBoard field name, or ``None`` when the packet lacks
        the complete finite Gen2 field set.
    """

    tokens = SIGNED_NUMBER.findall(raw_response)
    if len(tokens) < 17:
        return None
    values = [float(token) for token in tokens]
    if not all(math.isfinite(value) for value in values):
        return None

    measurements: dict[str, float] = {}

    def add_measurement(key: str, value: float) -> None:
        if value not in ATMOS41_ERROR_CODES:
            measurements[key] = value

    add_measurement("Solar", values[0])
    add_measurement("atmos41Precipitation", values[1])
    add_measurement("Strikes", values[2])
    add_measurement("StrikeDistance", values[3])
    add_measurement("windSpeed", values[4])
    add_measurement("windDirection", values[5])
    add_measurement("gustWindSpeed", values[6])
    add_measurement("airTemperature", values[7])
    add_measurement("vaporPressure", values[8])
    add_measurement("atmosphericPressure", values[9])
    relative_humidity_fraction = values[10]
    if relative_humidity_fraction not in ATMOS41_ERROR_CODES:
        measurements["relativeHumidityFraction"] = relative_humidity_fraction
        measurements["relativeHumidity"] = (
            math.floor(relative_humidity_fraction * 10000 + 0.5) / 100
        )
    add_measurement("humiditySensorTemperature", values[11])
    add_measurement("xOrientation", values[12])
    add_measurement("yOrientation", values[13])
    add_measurement("northWindSpeed", values[15])
    add_measurement("eastWindSpeed", values[16])
    return measurements


def chunk_ranges(start_ts: int, end_ts: int, chunk_ms: int) -> Iterator[tuple[int, int]]:
    """Yield inclusive, non-overlapping ranges covering one requested interval.

    Args:
        start_ts: First timestamp to include, in Unix milliseconds.
        end_ts: Final timestamp to include, in Unix milliseconds.
        chunk_ms: Maximum inclusive range width in milliseconds.

    Yields:
        Inclusive ``(start, end)`` ranges in ascending order.
    """

    if start_ts > end_ts:
        return
    cursor = start_ts
    while cursor <= end_ts:
        chunk_end = min(cursor + chunk_ms - 1, end_ts)
        yield cursor, chunk_end
        cursor = chunk_end + 1


def timeseries_path(*, keys: Iterable[str], start_ts: int, end_ts: int, limit: int) -> str:
    """Build a bounded raw-timeseries request for the configured ATMOS device.

    Args:
        keys: Telemetry keys to request.
        start_ts: Inclusive lower timestamp in Unix milliseconds.
        end_ts: Inclusive upper timestamp in Unix milliseconds.
        limit: Maximum records returned per key.

    Returns:
        ThingsBoard API path with an unaggregated, ascending range query.
    """

    query = urlencode(
        {
            "keys": ",".join(keys),
            "startTs": start_ts,
            "endTs": end_ts,
            "limit": limit,
            "agg": "NONE",
            "orderBy": "ASC",
        }
    )
    return f"/api/plugins/telemetry/DEVICE/{DEVICE_ID}/values/timeseries?{query}"


def fetch_timeseries(
    session: ThingsBoardSession,
    *,
    keys: Iterable[str],
    start_ts: int,
    end_ts: int,
    limit: int,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch one bounded telemetry range and normalize its row collections.

    Args:
        session: Authenticated ThingsBoard session.
        keys: Telemetry keys to request.
        start_ts: Inclusive lower timestamp in Unix milliseconds.
        end_ts: Inclusive upper timestamp in Unix milliseconds.
        limit: Maximum records returned per key.

    Returns:
        String-keyed telemetry rows; malformed keys and non-list collections are omitted.

    Raises:
        ValueError: If the tenant response is not an object.
    """

    payload = session_request(
        session,
        path=timeseries_path(
            keys=keys,
            start_ts=start_ts,
            end_ts=end_ts,
            limit=limit,
        ),
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard timeseries response is not an object")
    result: dict[str, list[dict[str, Any]]] = {}
    for key, rows in payload.items():
        if not isinstance(key, str) or not isinstance(rows, list):
            continue
        result[key] = [row for row in rows if isinstance(row, dict)]
    return result


def existing_timestamps(payload: Mapping[str, list[dict[str, Any]]]) -> dict[str, set[int]]:
    """Index already-persisted backfill values by key and exact timestamp.

    Args:
        payload: Existing ThingsBoard rows grouped by telemetry key.

    Returns:
        Every backfill key mapped to its set of valid integer timestamps.
    """

    timestamps = {key: set() for key in BACKFILL_KEYS}
    for key in BACKFILL_KEYS:
        for row in payload.get(key, []):
            timestamp = row.get("ts")
            if isinstance(timestamp, int):
                timestamps[key].add(timestamp)
    return timestamps


def audit_air_temperature_rows(
    raw_rows: Iterable[Mapping[str, Any]],
    existing_rows: Iterable[Mapping[str, Any]],
    *,
    start_ts: int,
    end_ts: int,
) -> dict[str, Any]:
    """Compare nearby stored air temperatures with retained raw-packet values.

    Padded source rows participate in one-to-one matching so a point near a chunk boundary
    cannot be reused. Only source timestamps inside the requested interval contribute to the
    returned counts and disagreement snapshot.

    Args:
        raw_rows: Raw ATMOS packets covering the interval plus near-match padding.
        existing_rows: Stored ``airTemperature`` rows covering the same padded interval.
        start_ts: Inclusive source-timestamp lower bound.
        end_ts: Inclusive source-timestamp upper bound.

    Returns:
        JSON-compatible coverage counts and snapshot rows for disagreeing nearby values.
    """

    expected_rows: list[tuple[int, float, str]] = []
    raw_rows_in_range = 0
    invalid_raw_rows = 0
    temperature_unavailable_rows = 0
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        in_range = isinstance(timestamp, int) and start_ts <= timestamp <= end_ts
        if in_range:
            raw_rows_in_range += 1
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            if in_range:
                invalid_raw_rows += 1
            continue
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            if in_range:
                invalid_raw_rows += 1
            continue
        air_temperature = measurements.get("airTemperature")
        if air_temperature is None:
            if in_range:
                temperature_unavailable_rows += 1
            continue
        expected_rows.append((timestamp, air_temperature, raw_response))
    expected_rows.sort()
    expected_timestamps = [timestamp for timestamp, _value, _raw in expected_rows]
    expected_by_value: dict[float, list[int]] = {}
    for timestamp, value, _raw in expected_rows:
        expected_by_value.setdefault(value, []).append(timestamp)

    stored_rows: list[tuple[int, float]] = []
    for row in existing_rows:
        timestamp = row.get("ts")
        try:
            value = float(row.get("value"))
        except (TypeError, ValueError):
            continue
        if isinstance(timestamp, int) and math.isfinite(value):
            stored_rows.append((timestamp, value))
    stored_rows.sort()
    stored_timestamps = [timestamp for timestamp, _value in stored_rows]
    unused_stored_rows = set(range(len(stored_rows)))

    expected_temperature_rows = 0
    nearby_existing_rows = 0
    matching_values = 0
    disagreeing_values = 0
    proven_legacy_split_defects = 0
    unresolved_nearby_disagreements = 0
    uniquely_mapped_disagreements = 0
    ambiguous_timestamp_disagreements = 0
    residuals_matching_other_raw_values = 0
    affected_rows: list[dict[str, Any]] = []
    for raw_timestamp, expected_value, raw_response in expected_rows:
        lower = bisect_left(
            stored_timestamps,
            raw_timestamp - LEGACY_NEAR_TOLERANCE_MS,
        )
        upper = bisect_right(
            stored_timestamps,
            raw_timestamp + LEGACY_NEAR_TOLERANCE_MS,
        )
        candidates = (index for index in range(lower, upper) if index in unused_stored_rows)
        nearest = min(
            candidates,
            key=lambda index: abs(stored_rows[index][0] - raw_timestamp),
            default=None,
        )
        if not start_ts <= raw_timestamp <= end_ts:
            if nearest is not None:
                unused_stored_rows.remove(nearest)
            continue

        expected_temperature_rows += 1
        if nearest is None:
            continue
        unused_stored_rows.remove(nearest)
        nearby_existing_rows += 1
        stored_timestamp, stored_value = stored_rows[nearest]
        if math.isclose(stored_value, expected_value, rel_tol=0.0, abs_tol=1e-9):
            matching_values += 1
            continue
        disagreeing_values += 1
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            raise AssertionError("Previously decoded ATMOS packet became invalid")
        vapor_pressure = measurements.get("vaporPressure")
        is_legacy_split_defect = (
            vapor_pressure is not None
            and expected_value <= 0
            and math.isclose(
                stored_value,
                vapor_pressure,
                rel_tol=0.0,
                abs_tol=1e-9,
            )
        )
        raw_candidate_lower = bisect_left(
            expected_timestamps,
            stored_timestamp - LEGACY_NEAR_TOLERANCE_MS,
        )
        raw_candidate_upper = bisect_right(
            expected_timestamps,
            stored_timestamp + LEGACY_NEAR_TOLERANCE_MS,
        )
        raw_candidate_timestamps = expected_timestamps[raw_candidate_lower:raw_candidate_upper]
        unique_timestamp_mapping = raw_candidate_timestamps == [raw_timestamp]
        if unique_timestamp_mapping:
            uniquely_mapped_disagreements += 1
        else:
            ambiguous_timestamp_disagreements += 1

        stored_value_source_timestamps = expected_by_value.get(stored_value, [])
        source_lower = bisect_left(
            stored_value_source_timestamps,
            stored_timestamp - LEGACY_DELAY_TOLERANCE_MS,
        )
        source_upper = bisect_right(
            stored_value_source_timestamps,
            stored_timestamp + LEGACY_DELAY_TOLERANCE_MS,
        )
        stored_value_source_timestamps = stored_value_source_timestamps[
            source_lower:source_upper
        ]
        matches_other_raw_value = any(
            timestamp != raw_timestamp for timestamp in stored_value_source_timestamps
        )
        if is_legacy_split_defect:
            proven_legacy_split_defects += 1
            classification = "legacy-plus-split-vapor-pressure"
        else:
            unresolved_nearby_disagreements += 1
            if matches_other_raw_value:
                residuals_matching_other_raw_values += 1
                classification = "unique-timestamp-stale-or-raced-value"
            else:
                classification = "unique-timestamp-unexplained-value"
        proposed_correction: dict[str, Any] | None
        if unique_timestamp_mapping:
            proposed_correction = {
                "ts": stored_timestamp,
                "value": expected_value,
            }
        else:
            classification = "ambiguous-timestamp-disagreement"
            proposed_correction = None
        affected_rows.append(
            {
                "rawTs": raw_timestamp,
                "storedTs": stored_timestamp,
                "timestampDeltaMs": stored_timestamp - raw_timestamp,
                "rawPacket": raw_response,
                "expectedAirTemperature": expected_value,
                "storedAirTemperature": stored_value,
                "rawVaporPressure": vapor_pressure,
                "classification": classification,
                "nearbyRawCandidateTimestamps": raw_candidate_timestamps,
                "uniqueTimestampMapping": unique_timestamp_mapping,
                "storedValueSourceRawTimestampsWithinTenMinutes": (
                    stored_value_source_timestamps
                ),
                "proposedCorrection": proposed_correction,
            }
        )

    return {
        "rawRows": raw_rows_in_range,
        "invalidRawRows": invalid_raw_rows,
        "temperatureUnavailableRows": temperature_unavailable_rows,
        "expectedTemperatureRows": expected_temperature_rows,
        "nearbyExistingRows": nearby_existing_rows,
        "matchingValues": matching_values,
        "disagreeingValues": disagreeing_values,
        "provenLegacySplitDefects": proven_legacy_split_defects,
        "unresolvedNearbyDisagreements": unresolved_nearby_disagreements,
        "uniquelyMappedDisagreements": uniquely_mapped_disagreements,
        "ambiguousTimestampDisagreements": ambiguous_timestamp_disagreements,
        "residualsMatchingOtherRawValues": residuals_matching_other_raw_values,
        "missingNearbyRows": expected_temperature_rows - nearby_existing_rows,
        "affectedRows": affected_rows,
    }


def matched_legacy_timestamps(
    raw_rows: Iterable[Mapping[str, Any]],
    existing_payload: Mapping[str, list[dict[str, Any]]],
) -> dict[str, set[int]]:
    """Match shifted legacy telemetry to its retained raw packet without changing values.

    Legacy calculated fields were usually persisted a few milliseconds after their source raw
    packet. A nearby row therefore counts as present regardless of its value. Unused rows that
    are not near any raw packet may represent a delayed write and count only when their value
    matches an unmatched decoded measurement. Nearby duplicate rows are never allowed to cover
    a different source packet.

    Args:
        raw_rows: Raw packets covering the reconciliation interval plus its tolerance padding.
        existing_payload: Existing target telemetry covering the same padded interval.

    Returns:
        Raw packet timestamps already represented by each shifted legacy key.
    """

    expected: dict[str, list[tuple[int, float]]] = {
        key: [] for key in LEGACY_RECONCILIATION_KEYS
    }
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            continue
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            continue
        for key in LEGACY_RECONCILIATION_KEYS:
            value = measurements.get(key)
            if value is not None:
                expected[key].append((timestamp, value))

    matched: dict[str, set[int]] = {key: set() for key in LEGACY_RECONCILIATION_KEYS}
    for key, expected_rows in expected.items():
        expected_rows.sort()
        expected_timestamps = [timestamp for timestamp, _value in expected_rows]
        existing_rows: list[tuple[int, float]] = []
        for row in existing_payload.get(key, []):
            timestamp = row.get("ts")
            try:
                value = float(row.get("value"))
            except (TypeError, ValueError):
                continue
            if isinstance(timestamp, int) and math.isfinite(value):
                existing_rows.append((timestamp, value))
        existing_rows.sort()
        existing_timestamps_for_key = [timestamp for timestamp, _value in existing_rows]
        unused = set(range(len(existing_rows)))

        for expected_timestamp, _expected_value in expected_rows:
            lower = bisect_left(
                existing_timestamps_for_key,
                expected_timestamp - LEGACY_NEAR_TOLERANCE_MS,
            )
            upper = bisect_right(
                existing_timestamps_for_key,
                expected_timestamp + LEGACY_NEAR_TOLERANCE_MS,
            )
            candidates = (index for index in range(lower, upper) if index in unused)
            nearest = min(
                candidates,
                key=lambda index: abs(existing_rows[index][0] - expected_timestamp),
                default=None,
            )
            if nearest is not None:
                unused.remove(nearest)
                matched[key].add(expected_timestamp)

        delayed_by_value: dict[float, list[tuple[int, int]]] = {}
        for index in unused:
            existing_timestamp, existing_value = existing_rows[index]
            insertion = bisect_left(expected_timestamps, existing_timestamp)
            neighbor_distances = [
                abs(expected_timestamps[neighbor] - existing_timestamp)
                for neighbor in (insertion - 1, insertion)
                if 0 <= neighbor < len(expected_timestamps)
            ]
            if neighbor_distances and min(neighbor_distances) <= LEGACY_NEAR_TOLERANCE_MS:
                continue
            delayed_by_value.setdefault(existing_value, []).append((existing_timestamp, index))
        for candidates_for_value in delayed_by_value.values():
            candidates_for_value.sort()

        for expected_timestamp, expected_value in expected_rows:
            if expected_timestamp in matched[key]:
                continue
            value_candidates = delayed_by_value.get(expected_value, [])
            candidate_timestamps = [timestamp for timestamp, _index in value_candidates]
            lower = bisect_left(
                candidate_timestamps,
                expected_timestamp - LEGACY_DELAY_TOLERANCE_MS,
            )
            upper = bisect_right(
                candidate_timestamps,
                expected_timestamp + LEGACY_DELAY_TOLERANCE_MS,
            )
            candidates = (
                value_candidates[position]
                for position in range(lower, upper)
                if value_candidates[position][1] in unused
            )
            nearest = min(
                candidates,
                key=lambda candidate: abs(candidate[0] - expected_timestamp),
                default=None,
            )
            if nearest is not None:
                unused.remove(nearest[1])
                matched[key].add(expected_timestamp)

    return matched


def missing_backfill_records(
    raw_rows: Iterable[Mapping[str, Any]],
    *,
    known_timestamps: Mapping[str, set[int]],
    matched_legacy: Mapping[str, set[int]] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Build writes for absent derived values without replacing existing telemetry.

    Args:
        raw_rows: Retained raw ATMOS packets with ``ts`` and ``value`` fields.
        known_timestamps: Existing timestamps grouped by each derived telemetry key.
        matched_legacy: Raw timestamps represented by shifted legacy telemetry rows.

    Returns:
        Timestamp-ordered write records and the number of malformed raw rows skipped.
    """

    records_by_timestamp: dict[int, dict[str, float]] = {}
    invalid_rows = 0
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            invalid_rows += 1
            continue
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            invalid_rows += 1
            continue
        missing_values: dict[str, float] = {}
        for key, value in measurements.items():
            if (
                matched_legacy is not None
                and key in LEGACY_RECONCILIATION_KEYS
                and timestamp in matched_legacy.get(key, set())
            ):
                continue
            if timestamp not in known_timestamps.get(key, set()):
                missing_values[key] = value
        if missing_values:
            records_by_timestamp.setdefault(timestamp, {}).update(missing_values)
    records = [
        {"ts": timestamp, "values": values}
        for timestamp, values in sorted(records_by_timestamp.items())
    ]
    return records, invalid_rows


def batches(records: list[dict[str, Any]], batch_size: int) -> Iterator[list[dict[str, Any]]]:
    """Yield bounded batches of timestamped write records.

    Args:
        records: Timestamped ThingsBoard write records.
        batch_size: Maximum records per batch.

    Yields:
        Consecutive batches that preserve input order.

    Raises:
        ValueError: If ``batch_size`` is not positive.
    """

    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    for offset in range(0, len(records), batch_size):
        yield records[offset : offset + batch_size]


def write_batch_with_retries(
    session: ThingsBoardSession,
    *,
    path: str,
    batch: list[dict[str, Any]],
    max_attempts: int,
    retry_delay_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, str | None]:
    """Write one batch with bounded exponential retry for transport failures.

    Args:
        session: Authenticated ThingsBoard session.
        path: Telemetry write API path.
        batch: Timestamped records to write.
        max_attempts: Total allowed attempts, including the initial request.
        retry_delay_seconds: Base delay multiplied exponentially after each failure.
        sleep: Delay callback, replaceable by tests.

    Returns:
        Retry count and an optional terminal error summary.

    Raises:
        ValueError: If the attempt count is not positive or the delay is negative.
    """

    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    if retry_delay_seconds < 0:
        raise ValueError("retry_delay_seconds must not be negative")

    for attempt in range(1, max_attempts + 1):
        try:
            session_request(session, path=path, method="POST", payload=batch)
        except (HTTPError, URLError, OSError) as error:
            if attempt == max_attempts:
                return attempt - 1, f"{type(error).__name__}: {error}"
            sleep(retry_delay_seconds * (2 ** (attempt - 1)))
        else:
            return attempt - 1, None
    raise AssertionError("write retry loop exited unexpectedly")


def first_raw_timestamp(session: ThingsBoardSession) -> int:
    """Return the earliest retained ATMOS raw-packet timestamp.

    Args:
        session: Authenticated ThingsBoard session.

    Returns:
        Earliest retained raw timestamp in Unix milliseconds.

    Raises:
        ValueError: If no valid retained raw timestamp exists.
    """

    now_ms = int(time.time() * 1000)
    payload = fetch_timeseries(
        session,
        keys=(RAW_KEY,),
        start_ts=1,
        end_ts=now_ms,
        limit=1,
    )
    rows = payload.get(RAW_KEY, [])
    if not rows or not isinstance(rows[0].get("ts"), int):
        raise ValueError("The ATMOS device has no retained raw data_data_sum telemetry")
    return rows[0]["ts"]


def audit_air_temperature_history(
    session: ThingsBoardSession,
    *,
    start_ts: int,
    end_ts: int,
    chunk_ms: int,
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Audit existing nearby air-temperature values without mutating telemetry.

    Args:
        session: Authenticated ThingsBoard session.
        start_ts: First raw-packet timestamp to inspect.
        end_ts: Final raw-packet timestamp to inspect.
        chunk_ms: Maximum inclusive read-window width in milliseconds.
        report_callback: Optional durable progress callback invoked after every chunk and at
            completion or failure.

    Returns:
        JSON-compatible audit report with coverage counts and all disagreeing nearby rows.

    Raises:
        ValueError: If ``chunk_ms`` is not positive.
    """

    if chunk_ms < 1:
        raise ValueError("chunk_ms must be positive")
    report: dict[str, Any] = {
        "deviceId": DEVICE_ID,
        "rawKey": RAW_KEY,
        "targetKey": "airTemperature",
        "startTs": start_ts,
        "endTs": end_ts,
        "nearTimestampToleranceMs": LEGACY_NEAR_TOLERANCE_MS,
        "chunks": 0,
        "rawRows": 0,
        "invalidRawRows": 0,
        "temperatureUnavailableRows": 0,
        "expectedTemperatureRows": 0,
        "nearbyExistingRows": 0,
        "matchingValues": 0,
        "disagreeingValues": 0,
        "provenLegacySplitDefects": 0,
        "unresolvedNearbyDisagreements": 0,
        "uniquelyMappedDisagreements": 0,
        "ambiguousTimestampDisagreements": 0,
        "residualsMatchingOtherRawValues": 0,
        "missingNearbyRows": 0,
        "affectedRows": [],
        "lastProcessedTs": start_ts - 1,
        "failedChunkStartTs": None,
        "failedChunkEndTs": None,
        "failure": None,
        "complete": False,
    }

    for chunk_start, chunk_end in chunk_ranges(start_ts, end_ts, chunk_ms):
        try:
            padded_start = max(1, chunk_start - LEGACY_DELAY_TOLERANCE_MS)
            padded_end = chunk_end + LEGACY_DELAY_TOLERANCE_MS
            payload = fetch_timeseries(
                session,
                keys=(RAW_KEY, "airTemperature"),
                start_ts=padded_start,
                end_ts=padded_end,
                limit=5000,
            )
            chunk_report = audit_air_temperature_rows(
                payload.get(RAW_KEY, []),
                payload.get("airTemperature", []),
                start_ts=chunk_start,
                end_ts=chunk_end,
            )
        except Exception as error:
            report["failedChunkStartTs"] = chunk_start
            report["failedChunkEndTs"] = chunk_end
            report["failure"] = f"{type(error).__name__}: {error}"
            if report_callback is not None:
                report_callback(report)
            return report

        report["chunks"] += 1
        for key in (
            "rawRows",
            "invalidRawRows",
            "temperatureUnavailableRows",
            "expectedTemperatureRows",
            "nearbyExistingRows",
            "matchingValues",
            "disagreeingValues",
            "provenLegacySplitDefects",
            "unresolvedNearbyDisagreements",
            "uniquelyMappedDisagreements",
            "ambiguousTimestampDisagreements",
            "residualsMatchingOtherRawValues",
            "missingNearbyRows",
        ):
            report[key] += chunk_report[key]
        report["affectedRows"].extend(chunk_report["affectedRows"])
        report["lastProcessedTs"] = chunk_end
        if report_callback is not None:
            report_callback(report)

    report["complete"] = True
    if report_callback is not None:
        report_callback(report)
    return report


def backfill_atmos41(
    session: ThingsBoardSession,
    *,
    start_ts: int,
    end_ts: int,
    chunk_ms: int,
    write_batch_size: int,
    max_write_attempts: int,
    write_retry_delay_seconds: float,
    apply: bool,
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Plan or apply an idempotent raw-packet replay over one time interval.

    Each successful chunk advances ``last_processed_ts`` and invokes ``report_callback``.
    A failed chunk records its bounds and error, invokes the callback, and returns an
    incomplete report so the caller can resume from durable progress.

    Args:
        session: Authenticated ThingsBoard session.
        start_ts: First source timestamp to reconcile, in Unix milliseconds.
        end_ts: Final source timestamp to reconcile, in Unix milliseconds.
        chunk_ms: Maximum inclusive read-window width in milliseconds.
        write_batch_size: Maximum timestamped records per write request.
        max_write_attempts: Total attempts allowed for each write batch.
        write_retry_delay_seconds: Base exponential retry delay.
        apply: Whether to write missing values; false performs a dry-run plan.
        report_callback: Optional durable progress callback invoked after every chunk and at
            completion or failure.

    Returns:
        JSON-compatible replay report containing counts, progress, and terminal state.

    Raises:
        ValueError: If ``chunk_ms`` is not positive.
    """

    if chunk_ms < 1:
        raise ValueError("chunk_ms must be positive")
    report: dict[str, Any] = {
        "device_id": DEVICE_ID,
        "raw_key": RAW_KEY,
        "target_keys": list(BACKFILL_KEYS),
        "start_ts": start_ts,
        "end_ts": end_ts,
        "apply": apply,
        "chunks": 0,
        "raw_rows": 0,
        "invalid_raw_rows": 0,
        "records_needing_backfill": 0,
        "values_needing_backfill": 0,
        "values_needing_backfill_by_key": {key: 0 for key in BACKFILL_KEYS},
        "written_records": 0,
        "written_values": 0,
        "written_values_by_key": {key: 0 for key in BACKFILL_KEYS},
        "write_retries": 0,
        "last_processed_ts": start_ts - 1,
        "failed_chunk_start_ts": None,
        "failed_chunk_end_ts": None,
        "failure": None,
        "complete": False,
    }
    target_path = f"/api/plugins/telemetry/DEVICE/{DEVICE_ID}/timeseries/ANY"

    for chunk_start, chunk_end in chunk_ranges(start_ts, end_ts, chunk_ms):
        try:
            padded_start = max(1, chunk_start - LEGACY_DELAY_TOLERANCE_MS)
            padded_end = chunk_end + LEGACY_DELAY_TOLERANCE_MS
            raw_payload = fetch_timeseries(
                session,
                keys=(RAW_KEY,),
                start_ts=padded_start,
                end_ts=padded_end,
                limit=5000,
            )
            padded_raw_rows = raw_payload.get(RAW_KEY, [])
            raw_rows = [
                row
                for row in padded_raw_rows
                if isinstance(row.get("ts"), int) and chunk_start <= row["ts"] <= chunk_end
            ]
            existing_payload = fetch_timeseries(
                session,
                keys=BACKFILL_KEYS,
                start_ts=padded_start,
                end_ts=padded_end,
                limit=5000,
            )
            records, invalid_rows = missing_backfill_records(
                raw_rows,
                known_timestamps=existing_timestamps(existing_payload),
                matched_legacy=matched_legacy_timestamps(
                    padded_raw_rows,
                    existing_payload,
                ),
            )
            report["chunks"] += 1
            report["raw_rows"] += len(raw_rows)
            report["invalid_raw_rows"] += invalid_rows
            report["records_needing_backfill"] += len(records)
            report["values_needing_backfill"] += sum(
                len(record["values"]) for record in records
            )
            for record in records:
                for key in record["values"]:
                    report["values_needing_backfill_by_key"][key] += 1
            if apply:
                for batch in batches(records, write_batch_size):
                    retries, failure = write_batch_with_retries(
                        session,
                        path=target_path,
                        batch=batch,
                        max_attempts=max_write_attempts,
                        retry_delay_seconds=write_retry_delay_seconds,
                    )
                    report["write_retries"] += retries
                    if failure is not None:
                        raise RuntimeError(failure)
                    report["written_records"] += len(batch)
                    report["written_values"] += sum(len(record["values"]) for record in batch)
                    for record in batch:
                        for key in record["values"]:
                            report["written_values_by_key"][key] += 1
        except Exception as error:
            report["failed_chunk_start_ts"] = chunk_start
            report["failed_chunk_end_ts"] = chunk_end
            report["failure"] = f"{type(error).__name__}: {error}"
            if report_callback is not None:
                report_callback(report)
            return report
        report["last_processed_ts"] = chunk_end
        if report_callback is not None:
            report_callback(report)
        print(
            f"processed through {chunk_end}: {report['written_records']} records, "
            f"{report['written_values']} values written",
            flush=True,
        )
    report["complete"] = True
    if report_callback is not None:
        report_callback(report)
    return report


__all__ = [
    "BACKFILL_KEYS",
    "DEVICE_ID",
    "LEGACY_RECONCILIATION_KEYS",
    "RAW_KEY",
    "audit_air_temperature_history",
    "audit_air_temperature_rows",
    "backfill_atmos41",
    "batches",
    "chunk_ranges",
    "existing_timestamps",
    "fetch_timeseries",
    "first_raw_timestamp",
    "matched_legacy_timestamps",
    "missing_backfill_records",
    "parse_atmos41_r0",
    "timeseries_path",
    "write_batch_with_retries",
]
