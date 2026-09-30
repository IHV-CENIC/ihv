#!/usr/bin/env python3
"""Keep seven UTC days of encrypted Mac backups after a complete daily set."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path


PATTERNS = {
    "chirpstack_integration": re.compile(r"chirpstack_integration-(\d{8}T\d{6}Z)\.dump\.age"),
    "chirpstack": re.compile(r"chirpstack-(\d{8}T\d{6}Z)\.dump\.age"),
    "redis": re.compile(r"redis-(\d{8}T\d{6}Z)\.rdb\.age"),
    "mosquitto": re.compile(r"mosquitto-(\d{8}T\d{6}Z)\.db\.age"),
    "mosquitto_archive": re.compile(r"mosquitto_archive-(\d{8}T\d{6}Z)\.db\.age"),
}


def checked_stamp(name: str, component: str) -> str:
    match = PATTERNS[component].fullmatch(name)
    if match is None:
        raise ValueError(f"Unexpected {component} backup name: {name}")
    return match.group(1)


def plan(home: Path, now: datetime) -> list[Path]:
    root = home / "Library/Application Support/IHV"
    today = now.astimezone(timezone.utc).strftime("%Y%m%d")
    cutoff = (now.astimezone(timezone.utc) - timedelta(days=7)).strftime("%Y%m%dT%H%M%SZ")
    receipts = {
        "chirpstack_integration": root / "chirpstack-archive-backup-state.json",
        "chirpstack": root / "chirpstack-core-backup-state.json",
        "state": root / "chirpstack-service-state-backup-state.json",
    }
    records = {key: json.loads(path.read_text()) for key, path in receipts.items()}
    for key, record in records.items():
        if record.get("status") != "ok":
            raise ValueError(f"{key} has no successful receipt")
        if (
            datetime.fromisoformat(record["completed_at"])
            .astimezone(timezone.utc)
            .strftime("%Y%m%d")
            != today
        ):
            raise ValueError(f"{key} has no current UTC-day receipt")
    selected = {
        "chirpstack_integration": records["chirpstack_integration"]["backup_file"],
        "chirpstack": records["chirpstack"]["backup_file"],
        **{
            key: records["state"]["backups"][key]["backup_file"]
            for key in ("redis", "mosquitto", "mosquitto_archive")
        },
    }
    directories = {
        "chirpstack_integration": root / "archive-backups/chirpstack_integration",
        "chirpstack": root / "archive-backups/chirpstack",
        "redis": root / "service-state-backups/redis",
        "mosquitto": root / "service-state-backups/mosquitto",
        "mosquitto_archive": root / "service-state-backups/mosquitto",
    }
    for component, name in selected.items():
        if checked_stamp(name, component)[:8] != today:
            raise ValueError(f"{component} has no current UTC-day backup")
        if not (directories[component] / name).is_file():
            raise ValueError(f"{component} current backup is missing")

    candidates: list[Path] = []
    for component, directory in directories.items():
        for path in directory.glob(f"{component}-*.age"):
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Unexpected local backup entry: {path}")
            if checked_stamp(path.name, component) < cutoff:
                candidates.append(path)
    return sorted(set(candidates))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    candidates = plan(args.home, datetime.now(timezone.utc))
    for path in candidates:
        print(f"{'Removing' if args.apply else 'Would remove'} {path}")
        if args.apply:
            path.unlink()
    print(f"Mac seven-day encrypted backup retention: {len(candidates)} files.")


if __name__ == "__main__":
    main()
