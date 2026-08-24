"""Build bounded Flux sources for sensor-history reconstruction."""

from __future__ import annotations

import json


PAYLOAD_MEASUREMENT_PREFIX = "device_frmpayload_data_"


def metadata_query(
    bucket: str,
    start: str,
    stop: str,
    *,
    device_name: str | None = None,
) -> str:
    """Build the device-uplink metadata query for one half-open history window.

    Args:
        bucket: InfluxDB bucket containing ChirpStack series.
        start: Inclusive RFC 3339 window boundary.
        stop: Exclusive RFC 3339 window boundary.
        device_name: Optional exact device-name restriction.

    Returns:
        Flux source projecting frame counter, RF, data-rate, frequency, and FPort metadata.
    """
    device_filter = _device_filter(device_name)
    return f"""
import "types"

from(bucket: {json.dumps(bucket)})
  |> range(start: time(v: {json.dumps(start)}), stop: time(v: {json.dumps(stop)}))
  |> filter(fn: (r) =>
    r._measurement == "device_uplink" and
    contains(value: r._field, set: ["f_cnt", "rssi", "snr"])
    {device_filter}
  )
  |> map(fn: (r) => ({{
    time: string(v: r._time),
    application_name: r.application_name,
    device_name: r.device_name,
    dev_eui: r.dev_eui,
    dr: r.dr,
    frequency: r.frequency,
    f_port: r.f_port,
    field: r._field,
    value: string(v: r._value),
    value_type: if types.isType(v: r._value, type: "int") then "int"
      else if types.isType(v: r._value, type: "uint") then "uint"
      else if types.isType(v: r._value, type: "float") then "float"
      else "string"
  }}))
  |> group()
""".strip()


def payload_query(
    bucket: str,
    start: str,
    stop: str,
    *,
    device_name: str | None = None,
) -> str:
    """Build the decoded-payload query for one half-open history window.

    Args:
        bucket: InfluxDB bucket containing ChirpStack series.
        start: Inclusive RFC 3339 window boundary.
        stop: Exclusive RFC 3339 window boundary.
        device_name: Optional exact device-name restriction.

    Returns:
        Flux source projecting typed decoded values plus packet identity and FPort.
    """
    device_filter = _device_filter(device_name)
    return f"""
import "strings"
import "types"

from(bucket: {json.dumps(bucket)})
  |> range(start: time(v: {json.dumps(start)}), stop: time(v: {json.dumps(stop)}))
  |> filter(fn: (r) =>
    strings.hasPrefix(v: r._measurement, prefix: {json.dumps(PAYLOAD_MEASUREMENT_PREFIX)}) and
    r._field == "value"
    {device_filter}
  )
  |> map(fn: (r) => ({{
    time: string(v: r._time),
    application_name: r.application_name,
    device_name: r.device_name,
    dev_eui: r.dev_eui,
    f_port: r.f_port,
    measurement: r._measurement,
    value: string(v: r._value),
    value_type: if types.isType(v: r._value, type: "int") then "int"
      else if types.isType(v: r._value, type: "uint") then "uint"
      else if types.isType(v: r._value, type: "float") then "float"
      else if types.isType(v: r._value, type: "bool") then "bool"
      else "string"
  }}))
  |> group()
""".strip()


def uplink_count_query(
    bucket: str,
    start: str,
    stop: str,
    *,
    device_name: str | None = None,
) -> str:
    """Build the independent source-identity count query for a history window.

    Args:
        bucket: InfluxDB bucket containing ChirpStack series.
        start: Inclusive RFC 3339 window boundary.
        stop: Exclusive RFC 3339 window boundary.
        device_name: Optional exact device-name restriction.

    Returns:
        Flux source producing one string-valued unique-uplink count row.
    """
    device_filter = _device_filter(device_name)
    return f"""
import "strings"

from(bucket: {json.dumps(bucket)})
  |> range(start: time(v: {json.dumps(start)}), stop: time(v: {json.dumps(stop)}))
  |> filter(fn: (r) =>
    ((r._measurement == "device_uplink" and
      contains(value: r._field, set: ["f_cnt", "rssi", "snr"])) or
    (strings.hasPrefix(v: r._measurement, prefix: {json.dumps(PAYLOAD_MEASUREMENT_PREFIX)}) and
      r._field == "value"))
    {device_filter}
  )
  |> map(fn: (r) => ({{identity: r.dev_eui + ":" + string(v: r._time)}}))
  |> group()
  |> unique(column: "identity")
  |> count(column: "identity")
  |> map(fn: (r) => ({{count: string(v: r.identity)}}))
""".strip()


def _device_filter(device_name: str | None) -> str:
    """Render an exact optional device predicate with Flux-safe JSON quoting."""
    return f" and r.device_name == {json.dumps(device_name)}" if device_name else ""


__all__ = [
    "PAYLOAD_MEASUREMENT_PREFIX",
    "metadata_query",
    "payload_query",
    "uplink_count_query",
]
