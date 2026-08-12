"""Write canonical PurpleAir records to the existing InfluxDB v2 telemetry bucket."""

from __future__ import annotations

import math
from typing import Any, Protocol
from urllib.parse import urlencode

from dashboard.influxdb.write_transport import InfluxWriteResponse, post_line_protocol


MEASUREMENT_NAME = "purpleair"
DEVICE_NAME = "PurpleAir-IHV"
USER_AGENT = "IHV PurpleAir telemetry collector"


class LinePoster(Protocol):
    """Describe the direct Influx line-write transport dependency."""

    def __call__(
        self,
        endpoint: str,
        *,
        token: str,
        payload: bytes,
        timeout: int,
        user_agent: str | None = None,
    ) -> InfluxWriteResponse:
        """Post one prepared line-protocol payload."""


def _escape_identifier(value: str) -> str:
    """Escape an Influx line-protocol measurement, tag, or field identifier."""

    return (
        value.replace("\\", "\\\\").replace(" ", "\\ ").replace(",", "\\,").replace("=", "\\=")
    )


def _escape_string_field(value: str) -> str:
    """Escape one Influx line-protocol string field value."""

    return value.replace("\\", "\\\\").replace('"', '\\"')


def _field_value(value: object) -> str:
    """Render one supported canonical telemetry value in line protocol."""

    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return f"{value}i"
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("InfluxDB fields must be finite")
        return repr(value)
    if isinstance(value, str):
        return f'"{_escape_string_field(value)}"'
    raise ValueError(f"Unsupported InfluxDB field type: {type(value).__name__}")


def line_protocol(record: dict[str, Any]) -> str:
    """Serialize one canonical PurpleAir record with stable identity tags."""

    timestamp = record.get("ts")
    values = record.get("values")
    if not isinstance(timestamp, int) or timestamp < 0:
        raise ValueError("PurpleAir telemetry record requires a non-negative integer ts")
    if not isinstance(values, dict):
        raise ValueError("PurpleAir telemetry record requires object-shaped values")
    sensor_identity = values.get("sensorIndex", values.get("sensorId"))
    if not isinstance(sensor_identity, str) or not sensor_identity:
        raise ValueError("PurpleAir telemetry record requires sensorIndex or sensorId")
    fields = {
        key: value
        for key, value in values.items()
        if key not in {"sensorId", "sensorIndex"} and isinstance(key, str) and key
    }
    if not fields:
        raise ValueError("PurpleAir telemetry record requires at least one InfluxDB field")
    tags = (
        f"device_name={_escape_identifier(DEVICE_NAME)},"
        f"sensor_index={_escape_identifier(sensor_identity)}"
    )
    rendered_fields = ",".join(
        f"{_escape_identifier(key)}={_field_value(fields[key])}" for key in sorted(fields)
    )
    return f"{MEASUREMENT_NAME},{tags} {rendered_fields} {timestamp}"


def write_telemetry(
    *,
    influxdb_url: str,
    org: str,
    bucket: str,
    token: str,
    records: list[dict[str, Any]],
    post: LinePoster = post_line_protocol,
) -> int:
    """Write timestamped records through a bucket-scoped InfluxDB API token."""

    if not influxdb_url.strip():
        raise ValueError("InfluxDB URL is required")
    if not org.strip():
        raise ValueError("InfluxDB organization is required")
    if not bucket.strip():
        raise ValueError("InfluxDB bucket is required")
    if not token:
        raise ValueError("InfluxDB write token is required")
    if not records:
        return 0
    query = urlencode({"org": org, "bucket": bucket, "precision": "ms"})
    endpoint = f"{influxdb_url.rstrip('/')}/api/v2/write?{query}"
    payload = ("\n".join(line_protocol(record) for record in records) + "\n").encode()
    response = post(
        endpoint,
        token=token,
        payload=payload,
        timeout=30,
        user_agent=USER_AGENT,
    )
    if response.status >= 400:
        message = response.body.decode(errors="replace")[:500]
        raise ValueError(f"PurpleAir InfluxDB write returned {response.status}: {message}")
    return len(records)


__all__ = ["DEVICE_NAME", "MEASUREMENT_NAME", "line_protocol", "write_telemetry"]
