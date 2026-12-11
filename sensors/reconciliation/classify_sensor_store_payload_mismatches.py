"""Classify cross-store payload digest mismatches on fixed packet pairs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from sensors.reconciliation import (
    sensor_store_payload_classification as payload_classification,
)
from sensors.reconciliation.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)
from sensors.reconciliation import sensor_store_payload_reads as payload_reads
from sensors.reconciliation.sensor_store_frame_reads import (
    read_postgres_frames,
    read_thingsboard_frames,
)
from sensors.reconciliation.sensor_store_sources import ThingsBoardSourceIndex
from sensors.thingsboard.ts_kv import frame_counter_key_id
from common.values.time_helpers import rfc3339_timestamp_ms, utc_now_iso


def classify_sensor_store_payload_mismatches(
    *,
    parity_report: Mapping[str, Any],
    thingsboard_connection: Any,
    postgres_connection: Any,
    device_names: set[str] | None = None,
) -> dict[str, Any]:
    """Classify every reported payload mismatch using current read-only source rows.

    Args:
        parity_report: Completed packet-parity report naming the window and devices.
        thingsboard_connection: ThingsBoard database connection.
        postgres_connection: Sensor-store database connection.
        device_names: Optional device names to classify. Every one must appear in the
            report with at least one mismatch.

    Returns:
        Per-device and per-mismatch classifications with repair-candidate totals.

    Raises:
        ValueError: If parity is incomplete, the report is malformed, a device has no
            ThingsBoard source, packet parity drifted since the report, or a selected
            device has no reported mismatch.
    """

    if not parity_report.get("all_counter_bearing_frames_match"):
        raise ValueError("packet parity must be complete before payload classification")
    start_ms = rfc3339_timestamp_ms(str(parity_report["window_start"]))
    end_ms = rfc3339_timestamp_ms(str(parity_report["window_end"]))
    sources = ThingsBoardSourceIndex.from_connection(thingsboard_connection)
    frame_counter_key = frame_counter_key_id(thingsboard_connection)

    device_results: list[dict[str, Any]] = []
    classified_devices: set[str] = set()
    classification_counts: Counter[str] = Counter()
    for device_report, mismatch_records in _reported_mismatches(parity_report):
        device_name = str(device_report["device_name"])
        if device_names is not None and device_name not in device_names:
            continue
        classified_devices.add(device_name)
        device_results.append(
            _classify_device(
                device_report,
                mismatch_records,
                sources=sources,
                thingsboard_connection=thingsboard_connection,
                postgres_connection=postgres_connection,
                frame_counter_key=frame_counter_key,
                start_ms=start_ms,
                end_ms=end_ms,
                classification_counts=classification_counts,
            )
        )

    if device_names is not None and classified_devices != device_names:
        missing = sorted(device_names - classified_devices)
        raise ValueError(f"parity report has no mismatches for selected devices: {missing}")
    return _classification_report(
        parity_report,
        device_results=device_results,
        classification_counts=classification_counts,
    )


def _reported_mismatches(
    parity_report: Mapping[str, Any],
) -> Iterator[tuple[Mapping[str, Any], list[Any]]]:
    """Yield each device that reported at least one decoded-payload mismatch.

    Entries are checked one at a time rather than up front, so a device that fails
    later in the run is still reported after the devices before it were classified.

    Args:
        parity_report: Completed packet-parity report.

    Yields:
        Each device entry paired with its non-empty mismatch records.

    Raises:
        ValueError: If the device list is absent, an entry is not an object, or a
            device's mismatch records are not a list.
    """

    devices = parity_report.get("devices")
    if not isinstance(devices, list):
        raise ValueError("parity report has no device list")
    for device_report in devices:
        if not isinstance(device_report, Mapping):
            raise ValueError("parity device entry must be an object")
        mismatch_records = device_report.get("decoded_payload_mismatches", [])
        if not isinstance(mismatch_records, list):
            raise ValueError("decoded payload mismatches must be a list")
        if not mismatch_records:
            continue
        yield device_report, mismatch_records


def _classify_device(
    device_report: Mapping[str, Any],
    mismatch_records: Sequence[Any],
    *,
    sources: ThingsBoardSourceIndex,
    thingsboard_connection: Any,
    postgres_connection: Any,
    frame_counter_key: int,
    start_ms: int,
    end_ms: int,
    classification_counts: Counter[str],
) -> dict[str, Any]:
    """Classify one device's reported mismatches against its current source rows.

    Args:
        device_report: One parity device entry.
        mismatch_records: That device's reported decoded-payload mismatches.
        sources: Shared ThingsBoard device index.
        thingsboard_connection: ThingsBoard database connection.
        postgres_connection: Sensor-store database connection.
        frame_counter_key: Telemetry key ID storing the LoRaWAN frame counter.
        start_ms: Inclusive window start in Unix milliseconds.
        end_ms: Exclusive window end in Unix milliseconds.
        classification_counts: Running classification totals, updated in place.

    Returns:
        The device's identity, matched frame count, and per-mismatch results.

    Raises:
        ValueError: If the device has no ThingsBoard source or packet parity drifted.
    """

    device_name = str(device_report["device_name"])
    dev_eui = str(device_report["dev_eui"]).lower()
    source = sources.match(dev_eui=dev_eui, device_name=device_name)
    mismatch_keys = _mismatch_keys(mismatch_records)
    matches = _matched_frames(
        device_name=device_name,
        device_id=str(source["id"]),
        dev_eui=dev_eui,
        thingsboard_connection=thingsboard_connection,
        postgres_connection=postgres_connection,
        frame_counter_key=frame_counter_key,
        start_ms=start_ms,
        end_ms=end_ms,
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
        result = payload_classification.classify_matched_payload_values(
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
    return {
        "device_name": device_name,
        "dev_eui": dev_eui,
        "matched_frame_count": len(matches),
        "mismatches": mismatch_results,
    }


def _matched_frames(
    *,
    device_name: str,
    device_id: str,
    dev_eui: str,
    thingsboard_connection: Any,
    postgres_connection: Any,
    frame_counter_key: int,
    start_ms: int,
    end_ms: int,
) -> list[tuple[FrameIdentity, FrameIdentity]]:
    """Read both stores' frames and refuse to classify if parity drifted since the report.

    A classification explains a reported mismatch against the current rows, so an
    unmatched frame on either side means the report no longer describes the sources.

    Args:
        device_name: Device name used in the drift message.
        device_id: ThingsBoard entity identifier.
        dev_eui: Lowercase DevEUI used for the Postgres read.
        thingsboard_connection: ThingsBoard database connection.
        postgres_connection: Sensor-store database connection.
        frame_counter_key: Telemetry key ID storing the LoRaWAN frame counter.
        start_ms: Inclusive window start in Unix milliseconds.
        end_ms: Exclusive window end in Unix milliseconds.

    Returns:
        The one-to-one packet pairs covering the window.

    Raises:
        ValueError: If either store holds a frame the other does not.
    """

    thingsboard_frames = read_thingsboard_frames(
        thingsboard_connection,
        device_id=device_id,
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
    return matches


def _classification_report(
    parity_report: Mapping[str, Any],
    *,
    device_results: Sequence[Mapping[str, Any]],
    classification_counts: Counter[str],
) -> dict[str, Any]:
    """Total the per-device classifications into the credential-free report.

    Args:
        parity_report: Source parity report, read for its window and record time.
        device_results: One entry per classified device.
        classification_counts: Classification totals across every mismatch.

    Returns:
        The classification report.
    """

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
        "devices": list(device_results),
        "credentials_in_report": False,
    }


def _mismatch_keys(records: Sequence[object]) -> set[str]:
    """Collect the canonical keys named by one device's mismatch records."""

    keys: set[str] = set()
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError("decoded payload mismatch must be an object")
        keys.add(str(record["key"]))
    return keys


__all__ = ["classify_sensor_store_payload_mismatches"]
