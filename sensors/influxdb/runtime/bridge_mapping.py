"""Convert Influx fields and mirrored PostgreSQL rows without transport effects.

Forward mapping retains device identity, numeric/text values, and tags. Reverse
mapping restores fields using the primary Influx server's current field types.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from psycopg2.extras import Json
from influxdb_client import Point

if TYPE_CHECKING:
    from sensors.influxdb.runtime import bridge_store


SKIP_TAGS = {"result", "table", "_start", "_stop", "_time", "_measurement", "_field", "_value"}


def record_to_row(rec, target: bridge_store.BucketTarget):
    """Influx record -> Timescale row tuple, preserving device identity."""
    tags = {
        k: v for k, v in rec.values.items() if k not in SKIP_TAGS and not k.startswith("_")
    }
    device = tags.get("device_name") or tags.get("dev_eui") or "unknown"
    measurement = f"{rec.get_measurement()}.{rec.get_field()}"

    raw = rec.get_value()
    num, txt = None, None
    if isinstance(raw, bool):
        num = 1.0 if raw else 0.0
    elif isinstance(raw, (int, float)):
        num = float(raw)
    else:
        txt = str(raw)
        try:
            num = float(txt)
            txt = None
        except (TypeError, ValueError):
            pass

    return (
        rec.get_time(),
        device,
        measurement,
        num,
        txt,
        Json(tags),
        target.bucket,
        target.organization,
    )


def repair_point(row, field_types):
    """Reconstruct one mirrored field using the primary's current field type."""
    stamp, device, measurement_name, value, value_text, tags = row
    measurement, field = measurement_name.rsplit(".", 1)
    point = Point(measurement)
    for key, value_tag in (tags or {}).items():
        if key not in SKIP_TAGS and value_tag is not None:
            point = point.tag(key, str(value_tag))
    point = point.tag("device_name", device)
    output = value if value is not None else (value_text or "")
    want = field_types.get((measurement, field))
    if want is bool:
        output = (
            bool(output)
            if not isinstance(output, str)
            else output.lower() in ("1", "true", "t")
        )
    elif want is int and isinstance(output, float):
        output = int(output)
    elif want is float and isinstance(output, int):
        output = float(output)
    elif want is str:
        output = str(output)
    return point.field(field, output).time(stamp)
