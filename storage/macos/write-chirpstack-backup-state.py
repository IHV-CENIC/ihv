#!/usr/bin/env python3
"""Write the state receipt of one Mac Studio ChirpStack backup run.

The database and service-state runners call this script. The archive watchdog and the
local retention script read the receipts. The script replaces a receipt atomically with
mode 0600, so a reader never sees a partial record.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SERVICE_STATE_COMPONENTS = ("redis", "mosquitto", "mosquitto_archive")


def backup_fields(name: str, size: str, sha256: str) -> dict[str, Any]:
    """Return the receipt fields of one verified encrypted file.

    Args:
        name: File name of the encrypted file, without a folder.
        size: File size in bytes, as decimal text.
        sha256: SHA-256 that matched the West S3 readback.

    Returns:
        The file name, size, and SHA-256 receipt fields.
    """

    return {"backup_file": name, "bytes": int(size), "sha256": sha256}


def parse_args() -> argparse.Namespace:
    """Parse one receipt kind and its fields.

    Returns:
        The parsed arguments, with ``kind`` set to the receipt kind.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    kinds = parser.add_subparsers(dest="kind", required=True)
    failing = kinds.add_parser("failing", help="Record a failed run.")
    failing.add_argument("state_file", type=Path)
    failing.add_argument("exit_code", type=int)
    database = kinds.add_parser("database", help="Record one verified database dump.")
    database.add_argument("state_file", type=Path)
    database.add_argument("backup", nargs=3, metavar=("NAME", "BYTES", "SHA256"))
    service = kinds.add_parser(
        "service-state", help="Record the verified Redis and Mosquitto files."
    )
    service.add_argument("state_file", type=Path)
    service.add_argument(
        "--backup",
        nargs=4,
        action="append",
        required=True,
        metavar=("COMPONENT", "NAME", "BYTES", "SHA256"),
    )
    args = parser.parse_args()
    if args.kind == "service-state":
        components = tuple(backup[0] for backup in args.backup)
        if components != SERVICE_STATE_COMPONENTS:
            parser.error(
                "service-state needs one --backup for each of "
                + ", ".join(SERVICE_STATE_COMPONENTS)
            )
    return args


def receipt(args: argparse.Namespace, now: str) -> dict[str, Any]:
    """Build the receipt for the parsed receipt kind.

    Args:
        args: Parsed receipt kind and fields.
        now: Current UTC time in ISO 8601 form.

    Returns:
        The receipt record that the watchdog and the retention script read.
    """

    if args.kind == "failing":
        return {"exit_code": args.exit_code, "failed_at": now, "status": "failing"}
    if args.kind == "database":
        return {**backup_fields(*args.backup), "completed_at": now, "status": "ok"}
    backups = {component: backup_fields(*fields) for component, *fields in args.backup}
    return {"backups": backups, "completed_at": now, "status": "ok"}


def main() -> None:
    """Replace the receipt file with the parsed record."""

    args = parse_args()
    record = receipt(args, datetime.now(timezone.utc).isoformat())
    temporary = args.state_file.with_name(args.state_file.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(record, stream, sort_keys=True)
        stream.write("\n")
    os.chmod(temporary, 0o600)
    os.replace(temporary, args.state_file)


if __name__ == "__main__":
    main()
