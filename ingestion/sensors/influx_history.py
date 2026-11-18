"""Stream bounded InfluxDB windows into canonical historical uplinks."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from sensors.influxdb.query_transport import stream_flux_csv_rows
from ingestion.sensors.contracts import (
    SensorUplink,
    historical_deduplication_id,
)
from ingestion.sensors import influx_history_queries as history_queries
from common.values.numeric_values import exact_int as _exact_int
from common.values.numeric_values import finite_float as _finite_float
from common.values.time_helpers import parse_rfc3339_ns


@dataclass
class _HistoricalUplink:
    """One historical uplink assembled from many Influx rows.

    Influx returns one row per field, so a single uplink arrives spread across rows
    that share a device and timestamp. This record accumulates them before the
    canonical uplink is built.
    """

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
    metadata_query = history_queries.metadata_query(
        bucket,
        start,
        stop,
        device_name=device_name,
    )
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

    payload_query = history_queries.payload_query(
        bucket,
        start,
        stop,
        device_name=device_name,
    )
    for row in stream_flux_csv_rows(base_url, token, org, payload_query, timeout=timeout):
        if row.get("time") == "time":
            continue
        record = _record_for_row(records, row)
        measurement = row.get("measurement", "")
        if not measurement.startswith(history_queries.PAYLOAD_MEASUREMENT_PREFIX):
            raise ValueError(f"unexpected payload measurement: {measurement!r}")
        key = measurement.removeprefix(history_queries.PAYLOAD_MEASUREMENT_PREFIX)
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

    query = history_queries.uplink_count_query(
        bucket,
        start,
        stop,
        device_name=device_name,
    )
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
    """Find or start the record one Influx row belongs to.

    Rows are keyed by device and observation time in nanoseconds, so every field of
    one uplink lands on the same record whatever order the rows arrive in.

    Args:
        records: Records assembled so far, updated in place.
        row: One decoded Influx CSV row.

    Returns:
        The record this row contributes to.

    Raises:
        ValueError: If the row lacks an identity field or holds an unusable number.
    """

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
    """Project one assembled record into the canonical uplink shape.

    A historical uplink carries no tenant or application identity, and its radio and
    transmission details are omitted rather than sent empty when Influx retained none.
    Its identity comes from the device and timestamp, so a replay stays idempotent.

    Args:
        record: One fully assembled historical uplink.

    Returns:
        The canonical uplink the repository stores.
    """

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


def _required(row: Mapping[str, str], name: str) -> str:
    """Read one required non-empty Influx field, naming it in the failure."""

    value = row.get(name, "")
    if not value:
        raise ValueError(f"Influx row is missing {name}")
    return value


def _optional_integer(value: str | None, name: str) -> int | None:
    """Read an optional exact integer, treating an empty field as absent."""

    if value in (None, ""):
        return None
    return _integer(value, name)


def _number(value: str | None, name: str) -> float:
    """Parse one Influx CSV value using the shared numeric diagnostic.

    Args:
        value: Raw CSV field value.
        name: Operator-facing field name used in validation errors.

    Returns:
        Parsed number, including non-finite values for the typed caller to reject.

    Raises:
        ValueError: If ``value`` is not numeric.
    """
    try:
        return float(value or "")
    except ValueError as exc:
        raise ValueError(f"Influx {name} must be numeric") from exc


def _integer(value: str | None, name: str) -> int:
    """Read one exact integer, rejecting a value a float cannot represent exactly."""

    number = _number(value, name)
    integer = _exact_int(number)
    if integer is None:
        raise ValueError(f"Influx {name} must be an exact integer")
    return integer


def _float(value: str | None, name: str) -> float:
    """Read one finite float, rejecting an infinity or a not-a-number reading."""

    number = _number(value, name)
    finite = _finite_float(number)
    if finite is None:
        raise ValueError(f"Influx {name} must be finite")
    return finite


def _typed_value(value: str | None, value_type: str | None) -> object:
    """Decode one payload field using the type Influx recorded alongside it.

    Influx returns every value as text, so the recorded type is the only way to
    restore the original JSON type of a decoded payload field.

    Args:
        value: Raw CSV field value.
        value_type: Influx value type, such as ``int``, ``float``, or ``bool``.

    Returns:
        The value in its original JSON type.

    Raises:
        ValueError: If the value is absent or does not match its recorded type.
    """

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
