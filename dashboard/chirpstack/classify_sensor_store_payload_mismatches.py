"""Classify cross-store payload digest mismatches on fixed packet pairs."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
import hashlib
from typing import Any

from dashboard.chirpstack.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)
from dashboard.chirpstack.sensor_store_parity import (
    read_postgres_frames,
    read_thingsboard_frames,
)
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from scripts.time_helpers import rfc3339_timestamp_ms, utc_now_iso


FrameValueKey = tuple[int, int]
PayloadValues = Mapping[FrameValueKey, Sequence[str]]
MutablePayloadValues = dict[str, dict[FrameValueKey, list[str]]]
_SAMPLE_LIMIT = 5


def classify_matched_payload_values(
    matches: Sequence[tuple[FrameIdentity, FrameIdentity]],
    *,
    thingsboard_values: PayloadValues,
    postgres_values: PayloadValues,
) -> dict[str, Any]:
    """Explain one digest mismatch against the complete packet-pair mapping."""

    equal_frames = 0
    conflicting_frames = 0
    postgres_only_scalar_frames = 0
    postgres_only_non_scalar_frames = 0
    thingsboard_only_scalar_frames = 0
    thingsboard_only_non_scalar_frames = 0
    samples: list[dict[str, Any]] = []
    matched_thingsboard_frames: set[FrameValueKey] = set()
    matched_postgres_frames: set[FrameValueKey] = set()

    for thingsboard_frame, postgres_frame in matches:
        thingsboard_key = (
            thingsboard_frame.timestamp_ms,
            thingsboard_frame.frame_counter,
        )
        postgres_key = (postgres_frame.timestamp_ms, postgres_frame.frame_counter)
        matched_thingsboard_frames.add(thingsboard_key)
        matched_postgres_frames.add(postgres_key)
        thingsboard = Counter(thingsboard_values.get(thingsboard_key, ()))
        postgres = Counter(postgres_values.get(postgres_key, ()))
        if not thingsboard and not postgres:
            continue
        if thingsboard == postgres:
            equal_frames += 1
            continue
        if thingsboard and postgres:
            conflicting_frames += 1
            category = "matched_frame_value_conflict"
        elif thingsboard:
            if any(not value.startswith("j:") for value in thingsboard):
                thingsboard_only_scalar_frames += 1
            else:
                thingsboard_only_non_scalar_frames += 1
            category = "thingsboard_only_value_on_matched_frame"
        elif any(not value.startswith("j:") for value in postgres):
            postgres_only_scalar_frames += 1
            category = "missing_thingsboard_scalar_on_matched_frame"
        else:
            postgres_only_non_scalar_frames += 1
            category = "postgres_non_scalar_not_timeseries_repairable"
        if len(samples) < _SAMPLE_LIMIT:
            samples.append(
                _sample_record(
                    category,
                    thingsboard_frame=thingsboard_frame,
                    postgres_frame=postgres_frame,
                    thingsboard=thingsboard,
                    postgres=postgres,
                )
            )

    postgres_outside = sum(
        len(values)
        for frame_key, values in postgres_values.items()
        if frame_key not in matched_postgres_frames
    )
    thingsboard_outside = sum(
        len(values)
        for frame_key, values in thingsboard_values.items()
        if frame_key not in matched_thingsboard_frames
    )

    classifications: list[str] = []
    if postgres_only_scalar_frames:
        classifications.append("missing_thingsboard_scalar_on_matched_frame")
    if postgres_only_non_scalar_frames:
        classifications.append("postgres_non_scalar_not_timeseries_repairable")
    if conflicting_frames:
        classifications.append("matched_frame_value_conflict")
    if thingsboard_only_scalar_frames or thingsboard_only_non_scalar_frames:
        classifications.append("thingsboard_only_value_on_matched_frame")
    if postgres_outside:
        classifications.append("postgres_value_without_matched_counter_frame")
    if thingsboard_outside:
        classifications.append("thingsboard_value_without_matched_counter_frame")
    aggregate_values_equal = Counter(
        value for values in thingsboard_values.values() for value in values
    ) == Counter(value for values in postgres_values.values() for value in values)
    if not classifications and not aggregate_values_equal:
        classifications.append("ambiguous_duplicate_frame_value_alignment")
    if not classifications:
        classifications.append("resolved_since_source_report")

    if conflicting_frames or "ambiguous_duplicate_frame_value_alignment" in classifications:
        repair_decision = "manual_value_review_required"
    elif postgres_only_scalar_frames and thingsboard_only_scalar_frames:
        repair_decision = "manual_bidirectional_repair_review_required"
    elif postgres_only_scalar_frames:
        repair_decision = "review_missing_thingsboard_scalar_repair"
    elif thingsboard_only_scalar_frames:
        repair_decision = "review_missing_postgres_scalar_repair"
    elif postgres_only_non_scalar_frames:
        repair_decision = "no_scalar_timeseries_repair"
    else:
        repair_decision = "no_write_needed"

    return {
        "classifications": classifications,
        "repair_decision": repair_decision,
        "matched_frame_count": len(matches),
        "equal_value_frame_count": equal_frames,
        "conflicting_value_frame_count": conflicting_frames,
        "postgres_only_scalar_frame_count": postgres_only_scalar_frames,
        "postgres_only_non_scalar_frame_count": postgres_only_non_scalar_frames,
        "thingsboard_only_value_frame_count": (
            thingsboard_only_scalar_frames + thingsboard_only_non_scalar_frames
        ),
        "thingsboard_only_scalar_frame_count": thingsboard_only_scalar_frames,
        "thingsboard_only_non_scalar_frame_count": thingsboard_only_non_scalar_frames,
        "postgres_value_count": sum(len(values) for values in postgres_values.values()),
        "thingsboard_value_count": sum(len(values) for values in thingsboard_values.values()),
        "postgres_value_without_matched_counter_count": postgres_outside,
        "thingsboard_value_without_matched_counter_count": thingsboard_outside,
        "aggregate_values_equal": aggregate_values_equal,
        "samples": samples,
    }


def classify_sensor_store_payload_mismatches(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    postgres_connection: Any,
    device_names: set[str] | None = None,
) -> dict[str, Any]:
    """Classify every reported payload mismatch using current read-only source rows."""

    if not parity_report.get("all_counter_bearing_frames_match"):
        raise ValueError("packet parity must be complete before payload classification")
    start_ms = rfc3339_timestamp_ms(str(parity_report["window_start"]))
    end_ms = rfc3339_timestamp_ms(str(parity_report["window_end"]))
    thingsboard_devices = read_thingsboard_devices(thingsboard_connection)
    by_eui = {
        str(item["dev_eui"]).lower(): item
        for item in thingsboard_devices
        if item.get("dev_eui")
    }
    by_name = {str(item["name"]): item for item in thingsboard_devices}
    with thingsboard_connection.cursor() as cursor:
        cursor.execute("SELECT key_id FROM key_dictionary WHERE key = 'f_cnt'")
        row = cursor.fetchone()
    if row is None:
        raise ValueError("ThingsBoard has no f_cnt telemetry key")
    frame_counter_key = int(row[0])

    devices = parity_report.get("devices")
    if not isinstance(devices, list):
        raise ValueError("parity report has no device list")
    device_results: list[dict[str, Any]] = []
    classified_devices: set[str] = set()
    classification_counts: Counter[str] = Counter()
    for device_report in devices:
        if not isinstance(device_report, Mapping):
            raise ValueError("parity device entry must be an object")
        mismatch_records = device_report.get("decoded_payload_mismatches", [])
        if not isinstance(mismatch_records, list):
            raise ValueError("decoded payload mismatches must be a list")
        if not mismatch_records:
            continue
        device_name = str(device_report["device_name"])
        if device_names is not None and device_name not in device_names:
            continue
        classified_devices.add(device_name)
        dev_eui = str(device_report["dev_eui"]).lower()
        source = by_eui.get(dev_eui) or by_name.get(device_name)
        if source is None:
            raise ValueError(f"ThingsBoard source is missing for {device_name}")
        mismatch_keys = _mismatch_keys(mismatch_records)
        thingsboard_frames = read_thingsboard_frames(
            thingsboard_connection,
            device_id=str(source["id"]),
            frame_counter_key=frame_counter_key,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_frames = read_postgres_frames(
            postgres_connection,
            dev_eui=dev_eui,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        matches, thingsboard_only, postgres_only = match_frame_identities(
            thingsboard_frames,
            postgres_frames,
        )
        if thingsboard_only or postgres_only:
            raise ValueError(
                f"current packet parity drifted for {device_name}: "
                f"thingsboard_only={len(thingsboard_only)}, "
                f"postgres_only={len(postgres_only)}"
            )
        thingsboard_values = _read_thingsboard_payload_values(
            thingsboard_connection,
            device_id=str(source["id"]),
            frame_counter_key=frame_counter_key,
            canonical_keys=mismatch_keys,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_values = _read_postgres_payload_values(
            postgres_connection,
            dev_eui=dev_eui,
            canonical_keys=mismatch_keys,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        mismatch_results: list[dict[str, Any]] = []
        for mismatch in mismatch_records:
            if not isinstance(mismatch, Mapping):
                raise ValueError("decoded payload mismatch must be an object")
            key = str(mismatch["key"])
            result = classify_matched_payload_values(
                matches,
                thingsboard_values=thingsboard_values.get(key, {}),
                postgres_values=postgres_values.get(key, {}),
            )
            classification_counts.update(result["classifications"])
            mismatch_results.append(
                {
                    "key": key,
                    "source_report": {
                        "thingsboard": mismatch.get("thingsboard"),
                        "influx_postgres": mismatch.get("influx_postgres"),
                    },
                    **result,
                }
            )
        device_results.append(
            {
                "device_name": device_name,
                "dev_eui": dev_eui,
                "matched_frame_count": len(matches),
                "mismatches": mismatch_results,
            }
        )

    if device_names is not None and classified_devices != device_names:
        missing = sorted(device_names - classified_devices)
        raise ValueError(f"parity report has no mismatches for selected devices: {missing}")
    results = [item for device in device_results for item in device["mismatches"]]
    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "source_report_recorded_at": parity_report.get("recorded_at"),
        "window_start": parity_report["window_start"],
        "window_end": parity_report["window_end"],
        "scope": "reported decoded-payload mismatches on complete one-to-one packet pairs",
        "device_count": len(device_results),
        "mismatch_count": len(results),
        "classification_counts": dict(sorted(classification_counts.items())),
        "thingsboard_repair_candidate_frame_count": sum(
            int(item["postgres_only_scalar_frame_count"]) for item in results
        ),
        "postgres_repair_candidate_frame_count": sum(
            int(item["thingsboard_only_scalar_frame_count"]) for item in results
        ),
        "conflicting_value_frame_count": sum(
            int(item["conflicting_value_frame_count"]) for item in results
        ),
        "all_mismatches_classified": all(item["classifications"] for item in results),
        "devices": device_results,
        "credentials_in_report": False,
    }


def _mismatch_keys(records: Sequence[object]) -> set[str]:
    keys: set[str] = set()
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError("decoded payload mismatch must be an object")
        keys.add(str(record["key"]))
    return keys


def _read_thingsboard_payload_values(
    connection: Any,
    *,
    device_id: str,
    frame_counter_key: int,
    canonical_keys: set[str],
    start_ms: int,
    end_ms: int,
) -> MutablePayloadValues:
    with connection.cursor() as cursor:
        cursor.execute("SELECT key_id, key FROM key_dictionary WHERE key LIKE 'data_%%'")
        key_rows = [
            (int(key_id), str(key))
            for key_id, key in cursor
            if _canonical_thingsboard_key(str(key)) in canonical_keys
        ]
        if not key_rows:
            return {}
        cursor.execute(
            """
            SELECT t.ts, COALESCE(counter.long_v, counter.dbl_v::bigint), kd.key,
                   CASE
                     WHEN kd.key LIKE 'data_messages_0_%%Version'
                       AND t.dbl_v IS NOT NULL THEN
                       's:' || length(trim_scale(t.dbl_v::numeric)::text)::text || ':'
                         || trim_scale(t.dbl_v::numeric)::text
                     WHEN kd.key LIKE 'data_messages_0_%%Version'
                       AND t.long_v IS NOT NULL THEN
                       's:' || length(t.long_v::text)::text || ':' || t.long_v::text
                     WHEN t.dbl_v IS NOT NULL
                       THEN 'n:' || trim_scale(t.dbl_v::numeric)::text
                     WHEN t.long_v IS NOT NULL
                       THEN 'n:' || trim_scale(t.long_v::numeric)::text
                     WHEN t.str_v IS NOT NULL AND kd.key IN (
                       'data_sum', 'data_data_sum', 'data_datas_sum'
                     ) THEN
                       's:' || length(regexp_replace(
                         t.str_v, '[[:space:]]', '', 'g'
                       ))::text || ':' || regexp_replace(
                         t.str_v, '[[:space:]]', '', 'g'
                       )
                     WHEN t.str_v IS NOT NULL AND kd.key = 'data_payload' THEN
                       's:' || length(upper(trim(t.str_v)))::text || ':'
                         || upper(trim(t.str_v))
                     WHEN t.str_v IS NOT NULL
                       THEN 's:' || length(t.str_v)::text || ':' || t.str_v
                     WHEN t.bool_v IS NOT NULL
                       THEN 'b:' || t.bool_v::text
                     WHEN t.json_v IS NOT NULL
                       THEN 'j:' || t.json_v::jsonb::text
                   END AS canonical_value
            FROM ts_kv t
            JOIN key_dictionary kd ON kd.key_id = t.key
            JOIN ts_kv counter
              ON counter.entity_id = t.entity_id
             AND counter.ts = t.ts
             AND counter.key = %s
            WHERE t.entity_id = %s AND t.ts >= %s AND t.ts < %s
              AND t.key = ANY(%s)
            ORDER BY t.ts, kd.key
            """,
            (
                frame_counter_key,
                device_id,
                start_ms,
                end_ms,
                [item[0] for item in key_rows],
            ),
        )
        values: MutablePayloadValues = defaultdict(lambda: defaultdict(list))
        for timestamp_ms, frame_counter, raw_key, canonical_value in cursor:
            if canonical_value is not None:
                frame_key = (int(timestamp_ms), int(frame_counter))
                values[_canonical_thingsboard_key(str(raw_key))][frame_key].append(
                    str(canonical_value)
                )
        return {key: dict(by_timestamp) for key, by_timestamp in values.items()}


def _read_postgres_payload_values(
    connection: Any,
    *,
    dev_eui: str,
    canonical_keys: set[str],
    start_ms: int,
    end_ms: int,
) -> MutablePayloadValues:
    raw_keys = sorted(
        {
            raw_key
            for canonical_key in canonical_keys
            for raw_key in _postgres_raw_keys(canonical_key)
        }
    )
    if not raw_keys:
        return {}
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT u.observed_at_ns / 1000000, u.f_cnt, field.key,
                   CASE jsonb_typeof(field.value)
                     WHEN 'number' THEN CASE
                       WHEN field.key LIKE 'messages_0_%%Version' THEN
                         's:' || length(trim_scale(
                           (field.value #>> '{}')::numeric
                         )::text)::text || ':' || trim_scale(
                           (field.value #>> '{}')::numeric
                         )::text
                       ELSE 'n:' || trim_scale(
                         (field.value #>> '{}')::numeric
                       )::text
                     END
                     WHEN 'string' THEN CASE
                       WHEN field.key IN ('sum', 'data_sum', 'datas_sum') THEN
                         's:' || length(regexp_replace(
                           field.value #>> '{}', '[[:space:]]', '', 'g'
                         ))::text || ':' || regexp_replace(
                           field.value #>> '{}', '[[:space:]]', '', 'g'
                         )
                       WHEN field.key = 'payload' THEN
                         's:' || length(upper(trim(
                           field.value #>> '{}'
                         )))::text || ':' || upper(trim(field.value #>> '{}'))
                       ELSE 's:' || length(field.value #>> '{}')::text || ':'
                         || (field.value #>> '{}')
                     END
                     WHEN 'boolean' THEN 'b:' || (field.value #>> '{}')
                     ELSE 'j:' || field.value::text
                   END AS canonical_value
            FROM chirpstack.uplinks u
            CROSS JOIN LATERAL jsonb_each(u.object) AS field
            WHERE u.dev_eui = %s
              AND u.observed_at_ns >= %s AND u.observed_at_ns < %s
              AND u.f_cnt IS NOT NULL
              AND u.sources @> ARRAY['influxdb']::text[]
              AND field.key = ANY(%s)
            ORDER BY u.observed_at_ns, field.key
            """,
            (dev_eui, start_ms * 1_000_000, end_ms * 1_000_000, raw_keys),
        )
        values: MutablePayloadValues = defaultdict(lambda: defaultdict(list))
        for timestamp_ms, frame_counter, raw_key, canonical_value in cursor:
            frame_key = (int(timestamp_ms), int(frame_counter))
            values[_canonical_postgres_key(str(raw_key))][frame_key].append(
                str(canonical_value)
            )
        return {key: dict(by_timestamp) for key, by_timestamp in values.items()}


def _canonical_thingsboard_key(key: str) -> str:
    return "data_data_sum" if key == "data_sum" else key


def _canonical_postgres_key(key: str) -> str:
    return "data_data_sum" if key == "sum" else f"data_{key}"


def _postgres_raw_keys(canonical_key: str) -> tuple[str, ...]:
    if canonical_key == "data_data_sum":
        return ("sum", "data_sum")
    if not canonical_key.startswith("data_"):
        raise ValueError(f"payload key is not canonical: {canonical_key}")
    return (canonical_key.removeprefix("data_"),)


def _sample_record(
    category: str,
    *,
    thingsboard_frame: FrameIdentity,
    postgres_frame: FrameIdentity,
    thingsboard: Counter[str],
    postgres: Counter[str],
) -> dict[str, Any]:
    return {
        "category": category,
        "frame_counter": thingsboard_frame.frame_counter,
        "thingsboard_timestamp_ms": thingsboard_frame.timestamp_ms,
        "postgres_timestamp_ms": postgres_frame.timestamp_ms,
        "timestamp_delta_ms": postgres_frame.timestamp_ms - thingsboard_frame.timestamp_ms,
        "thingsboard_values": _fingerprints(thingsboard),
        "influx_postgres_values": _fingerprints(postgres),
    }


def _fingerprints(values: Counter[str]) -> list[dict[str, Any]]:
    return [
        {
            "sha256": hashlib.sha256(value.encode("utf-8")).hexdigest(),
            "canonical_length": len(value),
            "multiplicity": count,
        }
        for value, count in sorted(values.items())
    ]


__all__ = [
    "classify_matched_payload_values",
    "classify_sensor_store_payload_mismatches",
]
