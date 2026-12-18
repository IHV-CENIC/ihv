"""Own public reading fields and strict response validation without transport dependencies.

The anonymous API uses these record types. Its readers use the same fields and quality
vocabulary through :mod:`sensors.influxdb.public_pages`, which owns the requests and
pagination.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, fields
import math
import re
from typing import Any, NotRequired, TypedDict

from sensors.influxdb.public_quality import QUALITY_VALUES


COLUMNS = ("time", "sensor", "measurement", "value")
METADATA_COLUMNS = (
    "device_name",
    "dev_eui",
    "block",
    "label",
    "slope",
    "fix",
    "description",
    "application_name",
    "latitude",
    "longitude",
    "altitude_asl_m",
)
SENSOR_ALIAS = re.compile(r"sensor-[0-9a-f]{24}")


def _finite_number(value: Any) -> bool:
    """Accept a finite JSON number, but not a boolean."""
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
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


class PublicSensorIdentity(TypedDict):
    """One public sensor alias with the display fields of its inventory device."""

    sensor: str
    device_name: str | None
    block: str | None
    label: str | None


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
    depth_cm: NotRequired[float | None]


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


@dataclass(frozen=True)
class PublicReadingsContract:
    """Select exported columns and validate complete pages before sensor filtering.

    Attributes:
        include_metadata: Accept the full inventory field set as well as bare readings.
        include_quality: Require quality fields and validate their approved values.
        include_depth: Require the installed probe depth in cm, or null for other readings.
    """

    include_metadata: bool = False
    include_quality: bool = False
    include_depth: bool = False

    @property
    def columns(self) -> tuple[str, ...]:
        """Return the stable export column order for this selection."""
        return (
            COLUMNS
            + (METADATA_COLUMNS if self.include_metadata else ())
            + (tuple(QUALITY_VALUES) if self.include_quality else ())
            + (("depth_cm",) if self.include_depth else ())
        )

    @property
    def query_flags(self) -> dict[str, str]:
        """Return the request parameters that select this contract's optional field groups."""
        return {field.name: "true" for field in fields(self) if getattr(self, field.name)}

    def readings(self, page: dict[str, Any], measurement: str) -> Iterator[dict[str, Any]]:
        """Yield validated rows without copying their values or parsing timestamps.

        Args:
            page: Decoded public response with a list of readings.
            measurement: Measurement requested for this page.

        Yields:
            Original rows in response order, including rows outside a sensor selection.

        Raises:
            ValueError: If row fields, aliases, values, metadata or quality are invalid.
        """
        # Rows can omit inventory metadata even when it is requested.
        required = set(self.columns) - set(METADATA_COLUMNS)
        schemas = [required]
        if self.include_metadata:
            schemas.append(required | set(METADATA_COLUMNS))
        readings = page.get("readings")
        if not isinstance(readings, list):
            raise ValueError("Invalid public readings response.")
        for row in readings:
            if not isinstance(row, dict) or set(row) not in schemas:
                raise ValueError("Unexpected fields in public readings response.")
            value = row["value"]
            if (
                row["measurement"] != measurement
                or not isinstance(row["sensor"], str)
                or not SENSOR_ALIAS.fullmatch(row["sensor"])
                or not _finite_number(value)
            ):
                raise ValueError("Invalid public reading values.")
            for key in METADATA_COLUMNS:
                item = row.get(key)
                if item is None:
                    continue
                if key in {"latitude", "longitude", "altitude_asl_m"}:
                    if not _finite_number(item):
                        raise ValueError("Invalid public metadata values.")
                elif not isinstance(item, str):
                    raise ValueError("Invalid public metadata values.")
            if self.include_quality:
                for key, allowed in QUALITY_VALUES.items():
                    item = row[key]
                    if measurement.startswith("matric_"):
                        if not isinstance(item, str) or item not in allowed:
                            raise ValueError("Invalid public quality values.")
                    elif item is not None:
                        raise ValueError("Invalid public quality values.")
            depth = row.get("depth_cm")
            if depth is not None and (not _finite_number(depth) or depth <= 0):
                raise ValueError("Invalid public depth values.")
            yield row
