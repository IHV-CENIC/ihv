"""Record a soil probe redeployment or first deployment in the repository depth file.

The command checks the file, appends one change, and checks the whole file again before it
writes. It keeps the key order, the two-space indent, and the file mode. The file changes in
one atomic step, so a failed or invalid change leaves the file as it was.

The API image, the export, and ``load-probe-depths`` read this file. The API gives a new depth
only after its next image deploy.

Usage::

    python3 -m sensors.inventory.probe_depth_record record --dev-eui a84041d7245dcd90 \\
        --channel 2 --effective-from 2027-03-01T17:30:00Z --depth-cm 30.48
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import datetime, timedelta
import json
from pathlib import Path
import stat
import sys
from typing import Any

from common.io.json_helpers import write_json_object_atomically
from common.values.time_helpers import format_aware_rfc3339
from sensors.inventory.probe_depths import PROBE_DEPTHS_PATH, parse_probe_depths


def record_probe_depth_change(
    dev_eui: str,
    channel: int,
    effective_from: datetime,
    depth_cm: float,
    *,
    path: Path = PROBE_DEPTHS_PATH,
    device_name: str | None = None,
) -> dict[str, Any]:
    """Append one depth change to the record file and return it.

    A probe that the file does not list yet needs its inventory device name.

    :raises ValueError: If the time is not UTC, a new probe has no name, or the file
        rejects the change, for example a time that is not later than the last change.
    """
    if effective_from.utcoffset() != timedelta(0):
        raise ValueError("Give the change time in UTC.")
    key = dev_eui.casefold()
    document = json.loads(path.read_text())
    parse_probe_depths(document)
    change = {"effective_from": format_aware_rfc3339(effective_from), "depth_cm": depth_cm}
    entry = next(
        (
            probe
            for probe in document["probes"]
            if probe["dev_eui"].casefold() == key and probe["probe_channel"] == channel
        ),
        None,
    )
    if entry is None:
        if not device_name:
            raise ValueError(f"{key} channel {channel}: give the device name of a new probe.")
        entry = {
            "device_name": device_name,
            "dev_eui": key,
            "probe_channel": channel,
            "changes": [],
        }
        document["probes"].append(entry)
    entry["changes"].append(change)
    parse_probe_depths(document)
    write_json_object_atomically(
        path, document, file_mode=stat.S_IMODE(path.stat().st_mode), sort_keys=False
    )
    return {"dev_eui": key, "probe_channel": channel, **change}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return 0, or 2 when the change is invalid."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    record = commands.add_parser("record", help="Record one probe depth change.")
    record.add_argument("--dev-eui", required=True)
    record.add_argument("--channel", type=int, required=True, help="0 for a single probe.")
    record.add_argument("--effective-from", required=True, help="UTC time, ISO 8601.")
    record.add_argument("--depth-cm", type=float, required=True)
    record.add_argument("--device-name", help="Inventory name, for a new probe only.")
    record.add_argument("--file", type=Path, default=PROBE_DEPTHS_PATH)
    args = parser.parse_args(argv)
    try:
        change = record_probe_depth_change(
            args.dev_eui,
            args.channel,
            datetime.fromisoformat(args.effective_from),
            args.depth_cm,
            path=args.file,
            device_name=args.device_name,
        )
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    print(json.dumps(change))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
