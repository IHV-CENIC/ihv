"""Stream bounded InfluxDB windows into canonical historical uplinks."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import json
import math
from typing import Any

from dashboard.influxdb.query_transport import stream_flux_csv_rows
from map.sensor_ingestion.contracts import (
    SensorUplink,
    historical_deduplication_id,
)
from scripts.time_helpers import parse_rfc3339_ns


_PAYLOAD_PREFIX = "device_frmpayload_data_"


@dataclass
class _HistoricalUplink:
    observed_at_text: str
    application_name: str
    device_name: str
    dev_eui: str
    dr: int | None = None
    frequency: int | None = None
    f_cnt: int | None = None
    f_port: int | None = None
    rssi: int | None = None
    snr: float | None = None
    object: dict[str, Any] = field(default_factory=dict)


def read_influx_window(
    *,
    base_url: str,
    token: str,
    org: str,
    bucket: str,
    start: str,
    stop: str,
    timeout: int = 300,
    device_name: str | None = None,
) -> list[SensorUplink]:
    """Read one half-open Influx window into memory-safe canonical uplinks."""

    records: dict[tuple[str, int], _HistoricalUplink] = {}
    metadata_query = _metadata_query(bucket, start, stop, device_name=device_name)
    for row in stream_flux_csv_rows(base_url, token, org, metadata_query, timeout=timeout):
        if row.get("time") == "time":
            continue
        record = _record_for_row(records, row)
        field_name = row.get("field")
        if field_name == "f_cnt":
            record.f_cnt = _integer(row.get("value"), "f_cnt")
        elif field_name == "rssi":
            record.rssi = _integer(row.get("value"), "rssi")
        elif field_name == "snr":
            record.snr = _float(row.get("value"), "snr")

    payload_query = _payload_query(bucket, start, stop, device_name=device_name)
    for row in stream_flux_csv_rows(base_url, token, org, payload_query, timeout=timeout):
        if row.get("time") == "time":
            continue
        record = _record_for_row(records, row)
        measurement = row.get("measurement", "")
        if not measurement.startswith(_PAYLOAD_PREFIX):
            raise ValueError(f"unexpected payload measurement: {measurement!r}")
        key = measurement.removeprefix(_PAYLOAD_PREFIX)
        value = _typed_value(row.get("value"), row.get("value_type"))
        if key in record.object and record.object[key] != value:
            raise ValueError(
                f"conflicting Influx payload {key!r} for {record.dev_eui} at "
                f"{record.observed_at_text}"
            )
        record.object[key] = value
        if row.get("f_port") not in (None, ""):
            record.f_port = _integer(row.get("f_port"), "f_port")

    return [_canonical_uplink(record) for _, record in sorted(records.items())]


def count_influx_uplinks(
    *,
    base_url: str,
    token: str,
    org: str,
    bucket: str,
    start: str,
    stop: str,
    timeout: int = 300,
    device_name: str | None = None,
) -> int:
    """Return the independent source count for one half-open uplink window."""

    device_filter = f" and r.device_name == {_json(device_name)}" if device_name else ""
    query = f"""
import "strings"

from(bucket: {json.dumps(bucket)})
  |> range(start: time(v: {json.dumps(start)}), stop: time(v: {json.dumps(stop)}))
  |> filter(fn: (r) =>
    ((r._measurement == "device_uplink" and
      contains(value: r._field, set: ["f_cnt", "rssi", "snr"])) or
    (strings.hasPrefix(v: r._measurement, prefix: {_json(_PAYLOAD_PREFIX)}) and
      r._field == "value"))
    {device_filter}
  )
  |> map(fn: (r) => ({{identity: r.dev_eui + ":" + string(v: r._time)}}))
  |> group()
  |> unique(column: "identity")
  |> count(column: "identity")
  |> map(fn: (r) => ({{count: string(v: r.identity)}}))
""".strip()
    rows = list(stream_flux_csv_rows(base_url, token, org, query, timeout=timeout))
    if not rows:
        return 0
    if len(rows) != 1:
        raise ValueError(f"Influx count query returned {len(rows)} rows")
    return _integer(rows[0].get("count"), "uplink count")


def _record_for_row(
    records: dict[tuple[str, int], _HistoricalUplink],
    row: Mapping[str, str],
) -> _HistoricalUplink:
    observed_at_text = _required(row, "time")
    _observed_at, observed_at_ns = parse_rfc3339_ns(observed_at_text)
    dev_eui = _required(row, "dev_eui").lower()
    identity = (dev_eui, observed_at_ns)
    record = records.get(identity)
    if record is None:
        record = _HistoricalUplink(
            observed_at_text=observed_at_text,
            application_name=_required(row, "application_name"),
            device_name=_required(row, "device_name"),
            dev_eui=dev_eui,
            dr=_optional_integer(row.get("dr"), "dr"),
            frequency=_optional_integer(row.get("frequency"), "frequency"),
            f_port=_optional_integer(row.get("f_port"), "f_port"),
        )
        records[identity] = record
    return record


def _canonical_uplink(record: _HistoricalUplink) -> SensorUplink:
    observed_at, observed_at_ns = parse_rfc3339_ns(record.observed_at_text)
    rx_info: tuple[Mapping[str, Any], ...] = ()
    if record.rssi is not None or record.snr is not None:
        rx_info = ({"rssi": record.rssi, "snr": record.snr},)
    tx_info = {
        key: value
        for key, value in {"frequency": record.frequency, "dr": record.dr}.items()
        if value is not None
    }
    return SensorUplink(
        deduplication_id=historical_deduplication_id(record.dev_eui, observed_at_ns),
        observed_at=observed_at,
        observed_at_ns=observed_at_ns,
        tenant_id=None,
        tenant_name=None,
        application_id=None,
        application_name=record.application_name,
        device_profile_id=None,
        device_profile_name=None,
        device_name=record.device_name,
        dev_eui=record.dev_eui,
        tags={},
        dev_addr=None,
        adr=None,
        dr=record.dr,
        f_cnt=record.f_cnt,
        f_port=record.f_port,
        confirmed=None,
        data=None,
        object=record.object,
        rx_info=rx_info,
        tx_info=tx_info,
        raw_event=None,
        sources=("influxdb", "thingsboard_reconciled"),
    )


def _metadata_query(
    bucket: str,
    start: str,
    stop: str,
    *,
    device_name: str | None = None,
) -> str:
    device_filter = f" and r.device_name == {_json(device_name)}" if device_name else ""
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


def _payload_query(
    bucket: str,
    start: str,
    stop: str,
    *,
    device_name: str | None = None,
) -> str:
    device_filter = f" and r.device_name == {_json(device_name)}" if device_name else ""
    return f"""
import "strings"
import "types"

from(bucket: {json.dumps(bucket)})
  |> range(start: time(v: {json.dumps(start)}), stop: time(v: {json.dumps(stop)}))
  |> filter(fn: (r) =>
    strings.hasPrefix(v: r._measurement, prefix: {_json(_PAYLOAD_PREFIX)}) and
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


def _json(value: object) -> str:
    return json.dumps(value)


def _required(row: Mapping[str, str], name: str) -> str:
    value = row.get(name, "")
    if not value:
        raise ValueError(f"Influx row is missing {name}")
    return value


def _optional_integer(value: str | None, name: str) -> int | None:
    if value in (None, ""):
        return None
    return _integer(value, name)


def _integer(value: str | None, name: str) -> int:
    try:
        number = float(value or "")
    except ValueError as exc:
        raise ValueError(f"Influx {name} must be numeric") from exc
    if not math.isfinite(number) or not number.is_integer():
        raise ValueError(f"Influx {name} must be an exact integer")
    return int(number)


def _float(value: str | None, name: str) -> float:
    try:
        number = float(value or "")
    except ValueError as exc:
        raise ValueError(f"Influx {name} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"Influx {name} must be finite")
    return number


def _typed_value(value: str | None, value_type: str | None) -> object:
    if value is None:
        raise ValueError("Influx payload value is absent")
    if value_type in {"int", "uint"}:
        return _integer(value, "payload value")
    if value_type == "float":
        return _float(value, "payload value")
    if value_type == "bool":
        if value not in {"true", "false"}:
            raise ValueError("Influx boolean payload is invalid")
        return value == "true"
    if value_type == "string":
        return value
    raise ValueError(f"unsupported Influx payload type: {value_type!r}")


__all__ = ["count_influx_uplinks", "read_influx_window"]
