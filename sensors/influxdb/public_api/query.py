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
from urllib.parse import parse_qs
from typing import NotRequired, TypedDict

from sensors.influxdb.public_api.decoded_measurements import (
    DECODED_FIELDS,
    RAW_MEASUREMENT,
    decode_reading,
    source_devices,
)
from sensors.influxdb.public_quality import PublicReadingQuality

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

# Deployment binds this inventory and the Python source to one immutable revision.
# Keep the mount path; resolving ConfigMap symlinks adds a revision directory.
_DEVICE_METADATA = json.loads(
    (Path(__file__).absolute().parents[2] / "device_block_map.json").read_text()
)["by_dev_eui"]


def timestamp(value: str) -> datetime:
    """Parse an explicit timezone-aware timestamp without accepting Flux expressions."""
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamps require a timezone")
    return result.astimezone(timezone.utc)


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

    @classmethod
    def parse(cls, query: str, now: datetime | None = None) -> Selection:
        """Reject extra fields, duplicate parameters, and excessive query sizes."""
        values = parse_qs(query, keep_blank_values=True, max_num_fields=8)
        if set(values) - {
            "measurement",
            "start",
            "stop",
            "limit",
            "offset",
            "include_metadata",
            "include_quality",
        }:
            raise ValueError("Unknown query parameter")
        if any(len(value) != 1 for value in values.values()):
            raise ValueError("Duplicate query parameter")
        params = {key: value[0] for key, value in values.items()}
        measurement = params.get("measurement", "temperature")
        if measurement not in MEASUREMENTS:
            raise ValueError("Select a measurement from /anonymous/v1/measurements")
        stop = (
            timestamp(params["stop"])
            if "stop" in params
            else (now or datetime.now(timezone.utc))
        )
        start = timestamp(params["start"]) if "start" in params else stop - timedelta(days=1)
        if not timedelta(0) < stop - start <= timedelta(days=31):
            raise ValueError("Select a positive time window of at most 31 days")
        limit, offset = int(params.get("limit", "10000")), int(params.get("offset", "0"))
        if not 1 <= limit <= 50000 or not 0 <= offset <= 1000000:
            raise ValueError("Limit must be 1..50000 and offset must be 0..1000000")
        for flag in ("include_metadata", "include_quality"):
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
        )

    @property
    def identity_column(self) -> str:
        """Select the upstream identity used for aliases and inventory lookup."""
        return "sensor_index" if self.measurement in PURPLEAIR_FIELDS else "dev_eui"

    def flux(self) -> str:
        """Generate one fixed-bucket read query; no client code reaches Flux."""
        measurement = json.dumps(MEASUREMENTS[self.measurement])
        decoded = self.measurement in DECODED_FIELDS
        field = json.dumps(PURPLEAIR_FIELDS.get(self.measurement, "value"))
        devices: tuple[str, ...] = ()
        if decoded:
            devices = source_devices(self.measurement)
        elif self.measurement in PURPLEAIR_FIELDS:
            devices = ("PurpleAir-IHV",)
        elif self.measurement == "uv_a_irradiance_w_m2":
            devices = ("SDI-12-LS-US915-6",)
        identity = self.identity_column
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
                f"|> range(start: time(v: {json.dumps(self.start)}), "
                f"stop: time(v: {json.dumps(self.stop)}))",
                f"|> filter(fn: (r) => r._measurement == {measurement} "
                f"and r._field == {field})",
                f"|> filter(fn: (r) => exists r.{identity})",
                device_filter,
                f'|> keep(columns: ["_time", "_value", "{identity}"])',
                "" if decoded else "|> toFloat()",
                "|> group()",
                f'|> sort(columns: ["_time", "{identity}", "_value"])',
                f"|> limit(n: {self.limit + 1}, offset: {self.offset})",
            ]
        )


class PublicDeviceMetadata(TypedDict):
    """Approved inventory fields, with nulls for missing values or unknown devices."""

    device_name: NotRequired[str | None]
    dev_eui: NotRequired[str | None]
    block: NotRequired[str | None]
    label: NotRequired[str | None]
    slope: NotRequired[str | None]
    fix: NotRequired[str | None]
    description: NotRequired[str | None]
    application_name: NotRequired[str | None]
    latitude: NotRequired[float | None]
    longitude: NotRequired[float | None]
    altitude_asl_m: NotRequired[float | None]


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


class PublicReading(PublicDeviceMetadata):
    """The complete allowlist of externally visible fields for one observation."""

    time: str
    sensor: str
    measurement: str
    value: float
    response_format: NotRequired[str | None]
    checksum_status: NotRequired[str | None]
    potential_quality: NotRequired[str | None]
    temperature_quality: NotRequired[str | None]


class PublicResponse(TypedDict):
    """Public observations and fixed pagination boundaries, without source tags."""

    source: str
    start: str
    stop: str
    measurement: str
    limit: int
    offset: int
    next_offset: int | None
    readings: list[PublicReading]


def public_rows(raw: str, selection: Selection, alias_key: bytes) -> PublicResponse:
    """Construct new response objects without copying tags or upstream error text."""
    rows: list[PublicReading] = []
    reader = csv.DictReader(io.StringIO(raw))
    scanned = 0
    has_more = False
    for row in reader:
        if row.get("error") or None in row:
            raise ValueError("Invalid upstream result")
        # Empty lines are ignored by DictReader. Repeated headers are not data.
        if row.get("_time") == "_time":
            continue
        # The cursor counts source rows, including omitted decoder errors. This
        # permits an empty filtered page to advance without skipping valid rows.
        if scanned == selection.limit:
            has_more = True
            break
        scanned += 1
        device = row.get(selection.identity_column, "")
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
        if selection.measurement in DECODED_FIELDS:
            decoded = decode_reading(
                selection.measurement,
                row["_value"],
                device_name=_DEVICE_METADATA.get(device, {}).get("device_name"),
            )
            if decoded is None:
                continue
            value, quality = decoded.value, decoded.quality
        else:
            value = float(row["_value"])
        if not math.isfinite(value):
            raise ValueError("Non-finite upstream reading")
        metadata: PublicDeviceMetadata = (
            device_metadata(None if selection.measurement in PURPLEAIR_FIELDS else device)
            if selection.include_metadata
            else {}
        )
        if selection.measurement in PURPLEAIR_FIELDS:
            # Separate provider identities from LoRaWAN EUIs while keeping each
            # PurpleAir sensor alias stable across channels and measurements.
            device = "purpleair:" + device
        alias = hmac.new(alias_key, device.encode(), hashlib.sha256).hexdigest()[:24]
        public: PublicReading = {
            "time": when,
            "sensor": f"sensor-{alias}",
            "measurement": selection.measurement,
            "value": value,
            **metadata,
        }
        if selection.include_quality:
            public.update(quality)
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
