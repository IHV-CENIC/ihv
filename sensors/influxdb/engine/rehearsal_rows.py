"""Canonical native Flux rows for retained InfluxDB rehearsal comparisons."""

import csv
import hashlib
import json
import math
import re
from datetime import datetime, timezone


def timestamp_ns(value):
    match = re.fullmatch(
        r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(Z|[+-]\d\d:\d\d)", value
    )
    assert match, "Invalid native point timestamp"
    stamp = datetime.fromisoformat(match[1] + ("+00:00" if match[3] == "Z" else match[3]))
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    seconds = (stamp - epoch).days * 86400 + (stamp - epoch).seconds
    return str(seconds * 1_000_000_000 + int((match[2] or "").ljust(9, "0")))


def normalized(obj):
    result = dict(obj)
    kind = result["__value_type"]
    value = result["_value"]
    result["_time"] = timestamp_ns(result["_time"])
    if kind == "double":
        number = float(value)
        assert math.isfinite(number), "Invalid native floating value"
        result["_value"] = number.hex()
    elif kind in ("long", "unsignedLong"):
        number = int(value)
        assert (-(2**63) <= number < 2**63) if kind == "long" else (0 <= number < 2**64)
        result["_value"] = str(number)
    elif kind == "boolean":
        assert value in ("true", "false")
    else:
        assert kind == "string"
    return result


def point_hashes(obj):
    obj = normalized(obj)
    identity = {
        key: value for key, value in obj.items() if key not in ("_value", "__value_type")
    }

    def encoded(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()

    return hashlib.sha256(encoded(obj)).digest(), hashlib.sha256(encoded(identity)).digest()


def parse_csv(lines):
    header = datatype = group = defaults = None
    signatures = {}
    for row in csv.reader(lines):
        if not row:
            continue
        if row[0] == "#datatype":
            datatype = row
            continue
        if row[0] == "#group":
            group = row
            continue
        if row[0] == "#default":
            defaults = row
            assert all(not value for value in row[3:]), "Unexpected series defaults"
            continue
        if row[0].startswith("#"):
            raise AssertionError("Unexpected CSV annotation")
        if row[1:3] == ["error", "reference"]:
            raise AssertionError("Native query returned CSV error")
        if row[1:3] == ["result", "table"] and "_value" in row and "_time" in row:
            header = row
            assert len(header) == len(set(header)), "Duplicate CSV header"
            assert datatype and group and defaults
            assert len(header) == len(datatype) == len(group) == len(defaults)
            assert all(value in ("true", "false") for value in group[1:])
            assert "_measurement" in header and "_field" in header and "table" in header
            value_type = datatype[header.index("_value")]
            assert value_type in ("double", "long", "unsignedLong", "boolean", "string")
            assert datatype[header.index("_time")] == "dateTime:RFC3339"
            series_columns = [
                i
                for i, key in enumerate(header)
                if key and key not in ("result", "table", "_start", "_stop", "_time", "_value")
            ]
            signatures = {}
            continue
        assert header and len(row) == len(header), "Truncated or unexpected CSV row"
        table = row[header.index("table")]
        assert table, "Missing CSV table identity"
        signature = tuple(row[i] for i in series_columns)
        assert signatures.setdefault(table, signature) == signature, (
            "Series changed within CSV table"
        )
        obj = {
            key: value
            for key, value in zip(header, row)
            if key
            and key not in ("result", "table", "_start", "_stop")
            and (value or key == "_value")
        }
        assert (
            all(obj.get(key) for key in ("_time", "_measurement", "_field"))
            and "_value" in obj
        )
        obj["__value_type"] = value_type
        yield obj
