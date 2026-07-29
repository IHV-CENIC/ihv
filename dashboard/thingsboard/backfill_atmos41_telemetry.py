"""Run the ATMOS 41 historical telemetry replay command.

The command authenticates to ThingsBoard, resolves an explicit or retained-source time range,
and delegates packet reconciliation and timestamp-preserving writes to the direct
``dashboard.thingsboard.atmos41_backfill`` owner. Apply mode requires a durable report path so
a failed run records the exact resume boundary.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any

from dashboard.thingsboard import atmos41_backfill as _atmos41_backfill
from dashboard.thingsboard.thingsboard_api import load_authenticated_session
from scripts.json_helpers import write_json


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser for dry-run and apply-mode replay.

    Returns:
        Parser with authentication, range, batching, retry, and report options.
    """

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
        help="Read and reconcile raw telemetry in this many hours per request (default: 24).",
    )
    parser.add_argument(
        "--write-batch-size",
        type=int,
        default=500,
        help="Timestamped records per ThingsBoard write request (default: 500).",
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--max-write-attempts", default=4, type=int)
    parser.add_argument("--write-retry-delay-seconds", default=2.0, type=float)
    parser.add_argument("--report", type=Path)
    return parser


def main() -> int:
    """Run a dry-run or an explicitly approved timestamp-preserving backfill.

    Returns:
        Zero after a complete replay or dry run; one when the replay report records a failure.

    Raises:
        ValueError: If retry/range settings are invalid or apply mode lacks a report path.
    """

    args = build_parser().parse_args()
    if args.chunk_hours <= 0:
        raise ValueError("--chunk-hours must be positive")
    if args.max_write_attempts < 1:
        raise ValueError("--max-write-attempts must be positive")
    if args.write_retry_delay_seconds < 0:
        raise ValueError("--write-retry-delay-seconds must not be negative")
    if args.apply and args.report is None:
        raise ValueError("--apply requires --report so the backfill outcome is recorded")

    session = load_authenticated_session(args.config)
    start_ts = (
        args.start_ts
        if args.start_ts is not None
        else _atmos41_backfill.first_raw_timestamp(session)
    )
    end_ts = args.end_ts if args.end_ts is not None else int(time.time() * 1000)

    def report_callback(report: dict[str, Any]) -> None:
        """Persist the latest replay checkpoint when the caller requested a report."""

        if args.report is not None:
            write_json(args.report, report, create_parents=True)

    report = _atmos41_backfill.backfill_atmos41(
        session,
        start_ts=start_ts,
        end_ts=end_ts,
        chunk_ms=int(args.chunk_hours * 60 * 60 * 1000),
        write_batch_size=args.write_batch_size,
        max_write_attempts=args.max_write_attempts,
        write_retry_delay_seconds=args.write_retry_delay_seconds,
        apply=args.apply,
        report_callback=report_callback if args.report is not None else None,
    )
    if args.report is not None:
        write_json(args.report, report, create_parents=True)
    print(json.dumps(report, indent=2))
    return 1 if report["failure"] is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
