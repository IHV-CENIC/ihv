"""Write canonical PurpleAir records to the existing InfluxDB v2 telemetry bucket."""

from __future__ import annotations

from typing import Any, Protocol

from sensors.influxdb.line_protocol import render_line
from sensors.transport.http_transport import HttpResponse
from sensors.influxdb.write_transport import bucket_write_endpoint, post_line_protocol
import sensors.purpleair.telemetry_values as _telemetry_values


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
    ) -> HttpResponse:
        """Post one prepared line-protocol payload."""


def line_protocol(record: dict[str, Any]) -> str:
    """Serialize one canonical PurpleAir record with stable identity tags."""

    timestamp = _telemetry_values.required_nonnegative_integer(
        record.get("ts"),
        error_message="PurpleAir telemetry record requires a non-negative integer ts",
    )
    values = record.get("values")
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
    return render_line(
        MEASUREMENT_NAME,
        {"device_name": DEVICE_NAME, "sensor_index": sensor_identity},
        fields,
        timestamp,
    )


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
    endpoint = bucket_write_endpoint(influxdb_url, org=org, bucket=bucket, precision="ms")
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
