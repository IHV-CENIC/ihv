"""Build the bounded ATMOS41 InfluxDB payload recovery plan.

This module owns the exact retained-source contract, timestamp-parity admission, typed line
protocol, and credential-free report schema without importing any live service client.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
import math
from typing import Any

from dashboard.influxdb.line_protocol import escape_measurement, render_tags


APPLICATION_NAME = "SDI-12-LS"
DEVICE_NAME = "SDI-12-LS-US915-3"
DEV_EUI = "a8404166ab5c5efb"
EXPECTED_PACKET_COUNT = 10_486
FIRST_RETAINED_TIMESTAMP_MS = 1_785_514_093_800
LAST_RETAINED_TIMESTAMP_MS = 1_786_288_958_607
QUERY_START_MS = 1_785_514_063_805
QUERY_END_MS = 1_786_290_158_382

PAYLOAD_FIELDS = {
    "data_BatV": ("device_frmpayload_data_BatV", "float"),
    "data_EXTI_Trigger": ("device_frmpayload_data_EXTI_Trigger", "string"),
    "data_Node_type": ("device_frmpayload_data_Node_type", "string"),
    "data_Payver": ("device_frmpayload_data_Payver", "float"),
    "data_data_sum": ("device_frmpayload_data_data_sum", "string"),
}
SOURCE_KEYS = (*PAYLOAD_FIELDS, "f_port")


def _field_value(value: object, kind: str) -> str:
    """Render one validated string or finite floating-point field value."""

    if kind == "string":
        # ChirpStack's canonical pre-outage Influx series strips carriage returns while
        # retaining a trailing line-feed emitted by some SDI-12 payloads.
        escaped = str(value).replace("\r", "").replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    if kind == "float":
        try:
            number = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"Influx float field is invalid: {value!r}") from error
        if not math.isfinite(number):
            raise ValueError(f"Influx float field must be finite: {value!r}")
        return str(number)
    raise ValueError(f"Unsupported Influx field kind: {kind}")


def _rows_by_timestamp(
    rows: Sequence[Mapping[str, object]],
    *,
    key: str,
) -> dict[int, object]:
    """Index one ThingsBoard key by unique integer timestamp."""

    indexed: dict[int, object] = {}
    for row in rows:
        timestamp = row.get("ts")
        if not isinstance(timestamp, int) or row.get("value") is None:
            raise ValueError(f"ThingsBoard {key} contains a malformed row")
        if timestamp in indexed:
            raise ValueError(f"ThingsBoard {key} contains duplicate timestamp {timestamp}")
        indexed[timestamp] = row["value"]
    return indexed


def validate_source_rows(
    payload: Mapping[str, Sequence[Mapping[str, object]]],
) -> dict[str, dict[int, object]]:
    """Require complete, timestamp-aligned payload rows across the bounded outage."""

    indexed = {key: _rows_by_timestamp(payload.get(key, ()), key=key) for key in SOURCE_KEYS}
    timestamp_sets = {key: set(values) for key, values in indexed.items()}
    expected_timestamps = timestamp_sets["data_data_sum"]
    if len(expected_timestamps) != EXPECTED_PACKET_COUNT:
        raise ValueError(
            "ATMOS source packet count changed: "
            f"expected {EXPECTED_PACKET_COUNT}, found {len(expected_timestamps)}"
        )
    if min(expected_timestamps) != FIRST_RETAINED_TIMESTAMP_MS:
        raise ValueError("ATMOS source first timestamp changed")
    if max(expected_timestamps) != LAST_RETAINED_TIMESTAMP_MS:
        raise ValueError("ATMOS source last timestamp changed")
    mismatched = [key for key in PAYLOAD_FIELDS if timestamp_sets[key] != expected_timestamps]
    if mismatched:
        raise ValueError(
            "ATMOS payload keys do not share exact timestamp parity: " + ", ".join(mismatched)
        )
    if not expected_timestamps.issubset(timestamp_sets["f_port"]):
        raise ValueError("ATMOS FPort rows do not cover every retained payload timestamp")
    if {str(indexed["f_port"][timestamp]) for timestamp in expected_timestamps} != {"2"}:
        raise ValueError("ATMOS outage payloads do not all use FPort 2")
    return indexed


def build_line_protocol(
    payload: Mapping[str, Sequence[Mapping[str, object]]],
) -> list[str]:
    """Build canonical packet-payload points at the retained source timestamps."""

    indexed = validate_source_rows(payload)
    timestamps = sorted(indexed["data_data_sum"])
    lines: list[str] = []
    for timestamp in timestamps:
        tags = {
            "application_name": APPLICATION_NAME,
            "dev_eui": DEV_EUI,
            "device_name": DEVICE_NAME,
            "f_port": str(indexed["f_port"][timestamp]),
        }
        rendered_tags = render_tags(tags)
        for source_key, (measurement, field_kind) in PAYLOAD_FIELDS.items():
            lines.append(
                f"{escape_measurement(measurement)},{rendered_tags} "
                f"value={_field_value(indexed[source_key][timestamp], field_kind)} "
                f"{timestamp}"
            )
    return lines


def build_report(*, apply: bool, line_count: int, statuses: Iterable[int]) -> dict[str, Any]:
    """Build a credential-free backfill report."""

    status_list = list(statuses)
    return {
        "schema_version": 1,
        "recorded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "device": DEVICE_NAME,
        "dev_eui": DEV_EUI,
        "source": "ThingsBoard retained telemetry",
        "timestamp_policy": "ThingsBoard timestamp used without synthetic offset",
        "packet_count": EXPECTED_PACKET_COUNT,
        "measurement_count": len(PAYLOAD_FIELDS),
        "point_count": line_count,
        "measurements": [value[0] for value in PAYLOAD_FIELDS.values()],
        "first_timestamp_ms": FIRST_RETAINED_TIMESTAMP_MS,
        "last_timestamp_ms": LAST_RETAINED_TIMESTAMP_MS,
        "apply": apply,
        "write_batch_count": len(status_list),
        "write_http_statuses": sorted(set(status_list)),
        "excluded": {
            "device_uplink": (
                "ThingsBoard did not retain the canonical per-packet frequency tag"
            ),
            "counter_only_frame_70675": (
                "No packet-payload measurements survived for this uplink"
            ),
            "device_status": "Outside the bounded packet-payload reconciliation scope",
        },
    }


__all__ = ["build_line_protocol", "build_report", "validate_source_rows"]
