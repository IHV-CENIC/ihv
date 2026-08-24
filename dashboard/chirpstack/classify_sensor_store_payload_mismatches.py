"""Classify cross-store payload digest mismatches on fixed packet pairs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
import hashlib
from typing import Any

from dashboard.chirpstack.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)
from dashboard.chirpstack import sensor_store_payload_reads as payload_reads
from dashboard.chirpstack.sensor_store_parity import (
    read_postgres_frames,
    read_thingsboard_frames,
)
from dashboard.influxdb.fleet_backfill_sources import read_thingsboard_devices
from scripts.time_helpers import rfc3339_timestamp_ms, utc_now_iso


_SAMPLE_LIMIT = 5


def classify_matched_payload_values(
    matches: Sequence[tuple[FrameIdentity, FrameIdentity]],
    *,
    thingsboard_values: payload_reads.PayloadValues,
    postgres_values: payload_reads.PayloadValues,
) -> dict[str, Any]:
    """Explain one digest mismatch against the complete packet-pair mapping."""

    equal_frames = 0
    conflicting_frames = 0
    postgres_only_scalar_frames = 0
    postgres_only_non_scalar_frames = 0
    thingsboard_only_scalar_frames = 0
    thingsboard_only_non_scalar_frames = 0
    samples: list[dict[str, Any]] = []
    matched_thingsboard_frames: set[payload_reads.FrameValueKey] = set()
    matched_postgres_frames: set[payload_reads.FrameValueKey] = set()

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
        thingsboard_values = payload_reads.read_thingsboard_payload_values(
            thingsboard_connection,
            device_id=str(source["id"]),
            frame_counter_key=frame_counter_key,
            canonical_keys=mismatch_keys,
            start_ms=start_ms,
            end_ms=end_ms,
        )
        postgres_values = payload_reads.read_postgres_payload_values(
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
