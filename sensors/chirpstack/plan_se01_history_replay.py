#!/usr/bin/env python3
"""Build a read-only SE01 recovery plan from exact Mac Studio archive rows."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from common.io.json_helpers import write_json
from sensors.chirpstack.dragino_se01_replay_plan import ArchiveUplink, plan_se01_replay


def load_archive_csv(path: Path) -> list[ArchiveUplink]:
    """Read a credential-free COPY export of exact FPort 2 and FPort 3 frames."""

    uplinks: list[ArchiveUplink] = []
    with path.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            timestamp = datetime.fromisoformat(row["event_time"].replace(" ", "T"))
            if timestamp.tzinfo is None:
                raise ValueError("Archive event_time must include a time zone")
            uplinks.append(
                ArchiveUplink(
                    device_name=row["device"],
                    f_port=int(row["port"]),
                    event_time_ms=round(timestamp.timestamp() * 1_000),
                    payload=bytes.fromhex(row["payload_hex"]),
                    event_id=row["deduplication_id"],
                )
            )
    return uplinks


def main() -> int:
    """Write candidates and hold reasons without accessing a sink."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--archive-csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source: Path = args.archive_csv
    plan = plan_se01_replay(load_archive_csv(source))
    report = {
        "schema_version": 1,
        "mode": "read_only",
        "source_sha256": sha256(source.read_bytes()).hexdigest(),
        "candidate_count": len(plan.candidates),
        "held_by_reason": plan.held_by_reason,
        "clock_models": plan.clock_models,
        "candidate_time_policy": "estimated_receive_time_ms_from_bracketed_clock_drift",
        "canonical_writes_authorized": False,
        "candidate_store_requires_explicit_apply": True,
        "candidates": [asdict(item) for item in plan.candidates],
    }
    write_json(args.output, report, create_parents=True, sort_keys=True)
    print(f"candidates={len(plan.candidates)} held={sum(plan.held_by_reason.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
