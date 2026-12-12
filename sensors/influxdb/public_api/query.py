"""Build fixed standby queries and serialize only approved public sensor fields."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import io
import json
import math
from pathlib import Path
from typing import Iterable, Iterator
from urllib.parse import parse_qs

from sensors.influxdb.public_api.decoded_measurements import (
    DECODED_FIELDS,
    RAW_MEASUREMENT,
    decode_reading,
    source_devices,
)
from sensors.inventory.probe_depths import load_probe_depths
from sensors.influxdb.public_quality import PublicReadingQuality
from sensors.influxdb.public_readings import (
    PublicDeviceMetadata,
    PublicReading,
    PublicResponse,
    PublicSensorIdentity,
)

# Reviewed numeric environmental measurements only. Device metadata comes from
# the maintained inventory, never arbitrary upstream tags or measurement discovery.
MEASUREMENTS = {
    "co2": "device_frmpayload_data_co2",
    "humidity": "device_frmpayload_data_humidity",
    "pressure": "device_frmpayload_data_pressure",
    "temperature": "device_frmpayload_data_temperature",
    "uv_a_irradiance_w_m2": "device_frmpayload_data_uv_a_irradiance_w_m2",
    "soil_conductivity": "device_frmpayload_data_conduct_SOIL",
    "soil_temperature": "device_frmpayload_data_temp_SOIL",
    "soil_water": "device_frmpayload_data_water_SOIL",
    "probe_temperature": "device_frmpayload_data_temp_DS18B20",
    "sensecap_temperature": "device_frmpayload_data_messages_0_measurementValue",
    "sensecap_humidity": "device_frmpayload_data_messages_1_measurementValue",
    "sensecap_co2": "device_frmpayload_data_messages_2_measurementValue",
}
for _probe in range(1, 5):
    for _alias, _source in [
        ("conductivity", "conduct"),
        ("temperature", "temp"),
        ("water", "water"),
    ]:
        MEASUREMENTS[f"soil_{_alias}_{_probe}"] = (
            f"device_frmpayload_data_{_source}_SOIL{_probe}"
        )

PURPLEAIR_FIELDS = {
    "purpleair_temperature_f": "temperatureF",
    "purpleair_humidity_percent": "humidityPct",
    "purpleair_pressure_hpa": "pressureMb",
}
for _size in ("1_0", "2_5", "10_0"):
    for _estimate, _source_estimate in (("atm", "Atm"), ("cf1", "Cf1")):
        for _channel in ("a", "b"):
            PURPLEAIR_FIELDS[f"purpleair_pm{_size}_{_estimate}_{_channel}_ug_m3"] = (
                f"pm{_size}{_source_estimate}{_channel.upper()}"
            )
MEASUREMENTS.update({name: "purpleair" for name in PURPLEAIR_FIELDS})

MEASUREMENTS.update({name: RAW_MEASUREMENT for name in DECODED_FIELDS})

# The native image packages the inventory with the API source.
_DEVICE_METADATA = json.loads(
    (Path(__file__).absolute().parents[2] / "data/device_block_map.json").read_text()
)["by_dev_eui"]
_PROBE_DEPTHS = load_probe_depths()


class ResponseLimit(ValueError):
    """A standby result passed a size limit of its route."""


def timestamp(value: str) -> datetime:
    """Parse an explicit timezone-aware timestamp without accepting Flux expressions."""
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamps require a timezone")
    return result.astimezone(timezone.utc)


def query_parameters(query: str, allowed: set[str]) -> dict[str, str]:
    """Return one value for each allowed parameter, rejecting unknown or repeated ones."""
    values = parse_qs(query, keep_blank_values=True, max_num_fields=len(allowed))
    if set(values) - allowed:
        raise ValueError("Unknown query parameter")
    if any(len(value) != 1 for value in values.values()):
        raise ValueError("Duplicate query parameter")
    return {key: value[0] for key, value in values.items()}


def measurement_window(
    params: dict[str, str], now: datetime | None = None
) -> tuple[str, datetime, datetime]:
    """Validate the measurement and a window of at most 31 days, by default the last day."""
    measurement = params.get("measurement", "temperature")
    if measurement not in MEASUREMENTS:
        raise ValueError("Select a measurement from /anonymous/v1/measurements")
    stop = (
        timestamp(params["stop"]) if "stop" in params else (now or datetime.now(timezone.utc))
    )
    start = timestamp(params["start"]) if "start" in params else stop - timedelta(days=1)
    if not timedelta(0) < stop - start <= timedelta(days=31):
        raise ValueError("Select a positive time window of at most 31 days")
    return measurement, start, stop


@dataclass(frozen=True)
class Selection:
    """Validated public query parameters with fixed absolute pagination boundaries."""

    measurement: str
    start: str
    stop: str
    limit: int
    offset: int
    include_metadata: bool = False
    include_quality: bool = False
    include_depth: bool = False

    @classmethod
    def parse(cls, query: str, now: datetime | None = None) -> Selection:
        """Reject extra fields, duplicate parameters, and excessive query sizes."""
        params = query_parameters(
            query,
            {
                "measurement",
                "start",
                "stop",
                "limit",
                "offset",
                "include_metadata",
                "include_quality",
                "include_depth",
            },
        )
        measurement, start, stop = measurement_window(params, now)
        limit, offset = int(params.get("limit", "10000")), int(params.get("offset", "0"))
        if not 1 <= limit <= 50000 or not 0 <= offset <= 1000000:
            raise ValueError("Limit must be 1..50000 and offset must be 0..1000000")
        for flag in ("include_metadata", "include_quality", "include_depth"):
            if params.get(flag, "false") not in {"true", "false"}:
                raise ValueError(f"Use true or false for {flag}")
        return cls(
            measurement,
            start.isoformat(),
            stop.isoformat(),
            limit,
            offset,
            params.get("include_metadata") == "true",
            params.get("include_quality") == "true",
            params.get("include_depth") == "true",
        )

    def flux(self) -> str:
        """Generate one fixed-bucket read query; no client code reaches Flux."""
        identity = identity_column(self.measurement)
        return "\n".join(
            [
                source_flux(self.measurement, self.start, self.stop),
                f'|> sort(columns: ["_time", "{identity}", "_value"])',
                f"|> limit(n: {self.limit + 1}, offset: {self.offset})",
            ]
        )


def identity_column(measurement: str) -> str:
    """Select the upstream identity used for aliases and inventory lookup."""
    return "sensor_index" if measurement in PURPLEAIR_FIELDS else "dev_eui"


def source_flux(measurement: str, start: str, stop: str) -> str:
    """Read one approved measurement as a single table of time, value, and identity."""
    decoded = measurement in DECODED_FIELDS
    field = json.dumps(PURPLEAIR_FIELDS.get(measurement, "value"))
    devices: tuple[str, ...] = ()
    if decoded:
        devices = source_devices(measurement)
    elif measurement in PURPLEAIR_FIELDS:
        devices = ("PurpleAir-IHV",)
    elif measurement == "uv_a_irradiance_w_m2":
        devices = ("SDI-12-LS-US915-6",)
    identity = identity_column(measurement)
    device_filter = (
        f"|> filter(fn: (r) => contains(value: r.device_name, set: {json.dumps(devices)}))"
        if devices
        else ""
    )
    # Retain identity for keyed aliases and the approved inventory lookup.
    # A single measurement avoids mixed numeric types across measurements.
    return "\n".join(
        [
            'from(bucket: "ihv")',
            f"|> range(start: time(v: {json.dumps(start)}), "
            f"stop: time(v: {json.dumps(stop)}))",
            f"|> filter(fn: (r) => r._measurement == {json.dumps(MEASUREMENTS[measurement])} "
            f"and r._field == {field})",
            f"|> filter(fn: (r) => exists r.{identity})",
            device_filter,
            f'|> keep(columns: ["_time", "_value", "{identity}"])',
            "" if decoded else "|> toFloat()",
            "|> group()",
        ]
    )


def device_metadata(dev_eui: str | None) -> PublicDeviceMetadata:
    """Project only approved fields from an exact canonical inventory match."""
    record = _DEVICE_METADATA.get(dev_eui, {})
    return {
        "device_name": record.get("device_name"),
        "dev_eui": dev_eui if record else None,
        "block": record.get("block"),
        "label": record.get("label"),
        "slope": record.get("slope"),
        "fix": record.get("fix"),
        "description": record.get("description"),
        "application_name": record.get("application_name"),
        "latitude": record.get("latitude"),
        "longitude": record.get("longitude"),
        "altitude_asl_m": record.get("altitude_asl_m"),
    }


def sensor_alias(device: str, alias_key: bytes) -> str:
    """Derive the stable public alias of one upstream identity with the private key."""
    return "sensor-" + hmac.new(alias_key, device.encode(), hashlib.sha256).hexdigest()[:24]


def sensor_identities(alias_key: bytes) -> list[PublicSensorIdentity]:
    """List each inventory alias with the display fields that metadata readings carry."""
    # Omit DevEUIs, descriptions, and locations, so a device that never reports keeps them.
    return sorted(
        (
            {
                "sensor": sensor_alias(dev_eui, alias_key),
                "device_name": record.get("device_name"),
                "block": record.get("block"),
                "label": record.get("label"),
            }
            for dev_eui, record in _DEVICE_METADATA.items()
        ),
        key=lambda item: item["sensor"],
    )


@dataclass(frozen=True)
class SourceReading:
    """One validated upstream reading before its public projection."""

    device: str
    time: str
    value: float
    quality: PublicReadingQuality


def source_rows(lines: Iterable[str]) -> Iterator[dict[str, str]]:
    """Yield upstream CSV data rows, failing closed on an upstream error row."""
    for row in csv.DictReader(lines):
        if row.get("error") or None in row:
            raise ValueError("Invalid upstream result")
        # Empty lines are ignored by DictReader. Repeated headers are not data.
        if row.get("_time") == "_time":
            continue
        yield row


def source_reading(row: dict[str, str], measurement: str) -> SourceReading | None:
    """Validate one upstream row, or return None for a frame that the decoder omits."""
    device = row.get(identity_column(measurement), "")
    if not device:
        raise ValueError("Missing upstream sensor identity")
    when = row["_time"]
    timestamp(when)  # Validate without discarding source nanoseconds.
    quality: PublicReadingQuality = {
        "response_format": None,
        "checksum_status": None,
        "potential_quality": None,
        "temperature_quality": None,
    }
    if measurement in DECODED_FIELDS:
        decoded = decode_reading(
            measurement,
            row["_value"],
            device_name=_DEVICE_METADATA.get(device, {}).get("device_name"),
        )
        if decoded is None:
            return None
        value, quality = decoded.value, decoded.quality
    else:
        value = float(row["_value"])
    if not math.isfinite(value):
        raise ValueError("Non-finite upstream reading")
    return SourceReading(device, when, value, quality)


def public_identity(device: str, measurement: str) -> str:
    """Return the identity behind a public alias."""
    # Separate provider identities from LoRaWAN EUIs while keeping each
    # PurpleAir sensor alias stable across channels and measurements.
    return "purpleair:" + device if measurement in PURPLEAIR_FIELDS else device


def public_rows(raw: str, selection: Selection, alias_key: bytes) -> PublicResponse:
    """Construct new response objects without copying tags or upstream error text."""
    rows: list[PublicReading] = []
    scanned = 0
    has_more = False
    for row in source_rows(io.StringIO(raw)):
        # The cursor counts source rows, including omitted decoder errors. This
        # permits an empty filtered page to advance without skipping valid rows.
        if scanned == selection.limit:
            has_more = True
            break
        scanned += 1
        reading = source_reading(row, selection.measurement)
        if reading is None:
            continue
        metadata: PublicDeviceMetadata = (
            device_metadata(
                None if selection.measurement in PURPLEAIR_FIELDS else reading.device
            )
            if selection.include_metadata
            else {}
        )
        device = public_identity(reading.device, selection.measurement)
        public: PublicReading = {
            "time": reading.time,
            "sensor": sensor_alias(device, alias_key),
            "measurement": selection.measurement,
            "value": reading.value,
            **metadata,
        }
        if selection.include_quality:
            public.update(reading.quality)
        if selection.include_depth:
            public["depth_cm"] = _PROBE_DEPTHS.reading_depth_cm(
                device, selection.measurement, reading.time
            )
        rows.append(public)
    return {
        "source": "influxdb-standby",
        "start": selection.start,
        "stop": selection.stop,
        "measurement": selection.measurement,
        "limit": selection.limit,
        "offset": selection.offset,
        "next_offset": selection.offset + selection.limit if has_more else None,
        "readings": rows[: selection.limit],
    }
