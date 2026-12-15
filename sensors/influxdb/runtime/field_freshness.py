"""Build approved field queries and assess timestamps without transport effects."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
import io
import json
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from sensors.influxdb.runtime.active_field_sources import FieldSource
else:
    from active_field_sources import FieldSource


def field_query(bucket: str, sources: Sequence[FieldSource]) -> str:
    """Select source timestamps per stable device, measurement and value field.

    Removing values before grouping avoids historical mixed-value type conflicts.
    Results from unapproved device/measurement pairs cannot qualify a target.
    """
    devices = sorted({source.dev_eui for source in sources})
    measurements = sorted({source.measurement for source in sources})
    return "\n".join(
        [
            f"from(bucket: {json.dumps(bucket)})",
            "|> range(start: -24h)",
            '|> filter(fn: (r) => exists r.dev_eui and r._field == "value")',
            f"|> filter(fn: (r) => contains(value: r.dev_eui, set: {json.dumps(devices)}))",
            "|> filter(fn: (r) => contains(value: r._measurement, "
            f"set: {json.dumps(measurements)}))",
            '|> keep(columns: ["_time", "dev_eui", "_measurement", "_field"])',
            '|> group(columns: ["dev_eui", "_measurement", "_field"])',
            '|> max(column: "_time")',
        ]
    )


def freshness_problems(
    response: str, sources: Sequence[FieldSource], *, now: datetime, max_age_minutes: int
) -> list[str]:
    """Require a recent timestamp for every approved active-device field.

    Annotated Flux CSV can repeat headers between tables. Missing fields and
    future or invalid timestamps fail closed. New points from another device,
    diagnostic field, or synthetic measurement cannot refresh a required source.
    """
    if now.tzinfo is None or not 0 < max_age_minutes <= 1440 or not sources:
        raise ValueError(
            "Field freshness requires sources, aware time and a limit within 24 hours."
        )
    expected = {(source.dev_eui, source.measurement, source.field) for source in sources}
    latest: dict[tuple[str, str, str], datetime] = {}
    invalid: set[tuple[str, str, str]] = set()
    header = None
    for values in csv.reader(io.StringIO(response)):
        if not values or values[0].startswith("#"):
            continue
        if "_time" in values and "_measurement" in values:
            header = values
            continue
        if header is None:
            continue
        row = dict(zip(header, values))
        key = (row.get("dev_eui", ""), row.get("_measurement", ""), row.get("_field", ""))
        if key not in expected:
            continue
        try:
            stamp = datetime.fromisoformat(row["_time"])
            if stamp.tzinfo is None or stamp > now:
                raise ValueError("Invalid source timestamp.")
        except (KeyError, ValueError):
            invalid.add(key)
            continue
        latest[key] = max(stamp, latest.get(key, stamp))
    problems = []
    maximum_age = timedelta(minutes=max_age_minutes)
    for source in sources:
        key = (source.dev_eui, source.measurement, source.field)
        label = f"{source.device_name}/{source.measurement}.{source.field}"
        current_stamp = latest.get(key)
        if key in invalid:
            problems.append(f"active field {label}: invalid timestamp")
        elif current_stamp is None:
            problems.append(f"active field {label}: no data in the last 24 hours")
        elif now - current_stamp > maximum_age:
            age = int((now - current_stamp).total_seconds() / 60)
            problems.append(
                f"active field {label}: {age} minutes old (threshold {max_age_minutes})"
            )
    return problems
