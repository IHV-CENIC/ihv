#!/usr/bin/env python3
"""Export public readings using the ECE 514 API capture approach."""

import argparse
from collections.abc import Iterable
import csv
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from typing import Any

# Running this file by path adds its script directory, but not the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import api_capture  # noqa: E402

COLUMNS = (*api_capture.CONTRACT.columns, "probe_channel")
TYPE_PREFIXES = {
    "soil": ("soil_", "matric_"),
    "soil-moisture": ("soil_water",),
    "soil-temperature": ("soil_temperature", "matric_temperature_c"),
    "matric": ("matric_",),
    "weather": ("atmos_",),
    "purpleair": ("purpleair_",),
}
SOIL_CHANNEL = re.compile(r"soil_(?:water|temperature|conductivity)_([1-4])")


def utc_timestamp(value: str) -> datetime:
    """Accept a UTC date or a timestamp with an explicit timezone."""
    if re.search(r"[.,][0-9]{7}", value):
        raise argparse.ArgumentTypeError(
            "API query timestamps allow up to six fractional digits."
        )
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return datetime.combine(
                date.fromisoformat(value), datetime.min.time(), timezone.utc
            )
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is not None:
            return stamp.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        pass
    raise argparse.ArgumentTypeError("Use YYYY-MM-DD or an ISO timestamp with a timezone.")


def select_measurements(catalog: list[str], sensor_types: list[str]) -> list[str]:
    """Resolve family names and exact public measurement names from the live catalog."""
    if not sensor_types:
        return catalog
    selected = set()
    for name in sensor_types:
        if name in TYPE_PREFIXES:
            matches = {key for key in catalog if key.startswith(TYPE_PREFIXES[name])}
        else:
            matches = {name} if name in catalog else set()
        if not matches:
            raise ValueError(f"No public measurements match {name!r}. Run list-measurements.")
        selected.update(matches)
    return [key for key in catalog if key in selected]


def export_rows(
    readings: Iterable[dict[str, Any]], blocks: set[str]
) -> Iterable[dict[str, Any]]:
    """Filter by deployed block and label numbered soil probe channels."""
    for reading in readings:
        if blocks and (reading["block"] or "").casefold() not in blocks:
            continue
        channel = SOIL_CHANNEL.fullmatch(reading["measurement"])
        yield {**reading, "probe_channel": int(channel[1]) if channel else None}


def write_export(output: Path, format_name: str, rows: Iterable[dict[str, Any]]) -> int:
    """Publish a complete export and keep the prior file if any page fails."""
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="",
        dir=output.parent,
        prefix=f".{output.name}.",
        suffix=".partial",
        delete=False,
    )
    path = Path(temporary.name)
    count = 0
    try:
        with temporary:
            if format_name == "csv":
                writer = csv.DictWriter(temporary, fieldnames=COLUMNS)
                writer.writeheader()
                for count, row in enumerate(rows, start=1):
                    writer.writerow(row)
            else:
                for count, row in enumerate(rows, start=1):
                    temporary.write(json.dumps({key: row[key] for key in COLUMNS}) + "\n")
        path.replace(output)
    finally:
        path.unlink(missing_ok=True)
    return count


def main(argv: list[str] | None = None) -> int:
    """Run schema discovery or a filtered public data export."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="Download readings to a file.")
    export.add_argument(
        "--start", required=True, type=utc_timestamp, help="Inclusive UTC bound."
    )
    export.add_argument(
        "--stop", required=True, type=utc_timestamp, help="Exclusive UTC bound."
    )
    export.add_argument(
        "--block", action="append", default=[], help="Block label. Repeat to add."
    )
    export.add_argument(
        "--sensor-type",
        action="append",
        default=[],
        metavar="FAMILY_OR_MEASUREMENT",
        help="Repeat to add a family or measurement. Families: " + ", ".join(TYPE_PREFIXES),
    )
    export.add_argument("--format", choices=("jsonl", "csv"), default="jsonl")
    export.add_argument("--output", required=True, type=Path)
    commands.add_parser("list-measurements", help="List measurement keys from the live API.")
    commands.add_parser("list-columns", help="List export columns without querying the API.")
    args = parser.parse_args(argv)

    try:
        if args.command == "list-columns":
            print("\n".join(COLUMNS))
        elif args.command == "list-measurements":
            print("\n".join(api_capture.list_measurements()))
        else:
            if args.start >= args.stop:
                raise ValueError("--stop must follow --start.")
            blocks = {block.strip().casefold() for block in args.block}
            if "" in blocks:
                raise ValueError("Block labels must contain a name.")
            measurements = select_measurements(
                api_capture.list_measurements(), args.sensor_type
            )
            readings = api_capture.capture_readings(measurements, args.start, args.stop)
            count = write_export(args.output, args.format, export_rows(readings, blocks))
            print(f"Wrote {count:,} readings to {args.output}", file=sys.stderr)
    except (ValueError, OSError) as error:
        print(f"{parser.prog}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
