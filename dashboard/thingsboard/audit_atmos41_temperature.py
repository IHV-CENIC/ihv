"""Snapshot nearby ATMOS 41 air-temperature disagreements from retained raw packets.

This read-only command authenticates to ThingsBoard, audits one explicit or full retained
range, and persists every nearby stored value that differs from its decoded source packet.
It never writes or deletes telemetry.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import time
from typing import Any

from dashboard.thingsboard import atmos41_backfill as _atmos41_backfill
from dashboard.thingsboard import atmos41_temperature_audit as _atmos41_temperature_audit
from dashboard.thingsboard.thingsboard_api import load_authenticated_session
from scripts.json_helpers import write_json


def build_parser() -> argparse.ArgumentParser:
    """Build the read-only temperature-audit command parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--start-ts", type=int)
    parser.add_argument("--end-ts", type=int)
    parser.add_argument(
        "--chunk-hours",
        type=float,
        default=24,
        help="Read and reconcile telemetry in this many hours per request (default: 24).",
    )
    parser.add_argument("--report", required=True, type=Path)
    return parser


def main() -> int:
    """Run the audit, persist its snapshot, and print a compact terminal summary."""

    args = build_parser().parse_args()
    if args.chunk_hours <= 0:
        raise ValueError("--chunk-hours must be positive")

    session = load_authenticated_session(args.config)
    start_ts = (
        args.start_ts
        if args.start_ts is not None
        else _atmos41_backfill.first_raw_timestamp(session)
    )
    end_ts = args.end_ts if args.end_ts is not None else int(time.time() * 1000)

    def report_callback(report: dict[str, Any]) -> None:
        """Persist the latest audit checkpoint."""

        write_json(args.report, report, create_parents=True)

    report = _atmos41_temperature_audit.audit_air_temperature_history(
        session,
        start_ts=start_ts,
        end_ts=end_ts,
        chunk_ms=int(args.chunk_hours * 60 * 60 * 1000),
        report_callback=report_callback,
    )
    report["generatedAt"] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    report["correctionProposal"] = {
        "applied": False,
        "candidateRows": report["uniquelyMappedDisagreements"],
        "legacySplitRows": report["provenLegacySplitDefects"],
        "residualRows": report["unresolvedNearbyDisagreements"],
        "residualsMatchingOtherRawValues": report["residualsMatchingOtherRawValues"],
        "excludedAmbiguousRows": report["ambiguousTimestampDisagreements"],
        "strategy": (
            "After explicit apply authorization, overwrite airTemperature only when the "
            "stored timestamp maps uniquely to one retained raw packet; retain this snapshot "
            "and do not mutate ambiguous timestamp mappings."
        ),
    }
    write_json(args.report, report, create_parents=True)
    summary = {key: value for key, value in report.items() if key != "affectedRows"}
    summary["snapshotRows"] = len(report["affectedRows"])
    print(json.dumps(summary, indent=2))
    return 1 if report["failure"] is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
