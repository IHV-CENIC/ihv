"""Re-decode retained Apogee SU-221 raw packets into canonical telemetry."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any

from dashboard.thingsboard.apogee_uv_backfill import (
    backfill_apogee_uv,
    first_raw_timestamp,
    resolve_device_id,
)
from dashboard.thingsboard.thingsboard_api import load_authenticated_session
from scripts.json_helpers import write_json


def build_parser() -> argparse.ArgumentParser:
    """Build the dry-run-first replay command parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--start-ts", type=int)
    parser.add_argument("--end-ts", type=int)
    parser.add_argument("--chunk-hours", type=float, default=24)
    parser.add_argument("--write-batch-size", type=int, default=500)
    parser.add_argument("--max-write-attempts", type=int, default=4)
    parser.add_argument("--write-retry-delay-seconds", type=float, default=2.0)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path)
    return parser


def _run(
    args: argparse.Namespace,
    *,
    apply: bool,
    report_callback: Any = None,
) -> dict[str, Any]:
    """Resolve current boundaries and execute one replay pass."""

    session = load_authenticated_session(args.config)
    current_device_id = resolve_device_id(session)
    start_ts = (
        args.start_ts
        if args.start_ts is not None
        else first_raw_timestamp(session, current_device_id=current_device_id)
    )
    end_ts = args.end_ts if args.end_ts is not None else int(time.time() * 1000)
    return backfill_apogee_uv(
        session,
        current_device_id=current_device_id,
        start_ts=start_ts,
        end_ts=end_ts,
        chunk_ms=int(args.chunk_hours * 60 * 60 * 1000),
        write_batch_size=args.write_batch_size,
        max_write_attempts=args.max_write_attempts,
        write_retry_delay_seconds=args.write_retry_delay_seconds,
        apply=apply,
        report_callback=report_callback,
    )


def main() -> int:
    """Plan or apply the replay and prove an applied run is idempotent."""

    args = build_parser().parse_args()
    if args.chunk_hours <= 0:
        raise ValueError("--chunk-hours must be positive")
    if args.write_batch_size < 1:
        raise ValueError("--write-batch-size must be positive")
    if args.max_write_attempts < 1:
        raise ValueError("--max-write-attempts must be positive")
    if args.write_retry_delay_seconds < 0:
        raise ValueError("--write-retry-delay-seconds must not be negative")
    if args.apply and args.report is None:
        raise ValueError("--apply requires --report")

    def checkpoint(report: dict[str, Any]) -> None:
        """Persist apply progress after every completed chunk."""

        if args.report is not None:
            write_json(args.report, report, create_parents=True, sort_keys=True)

    report = _run(
        args,
        apply=args.apply,
        report_callback=checkpoint if args.apply else None,
    )
    if args.apply and report["complete"]:
        verification_args = argparse.Namespace(**vars(args))
        verification_args.start_ts = report["start_ts"]
        verification_args.end_ts = report["end_ts"]
        report["post_apply_verification"] = _run(verification_args, apply=False)
        if report["post_apply_verification"]["records_needing_backfill"] != 0:
            report["failure"] = "Post-apply verification still found missing records"
            report["complete"] = False
    if report["failure"] is not None:
        report["result"] = "failed"
    elif args.apply:
        report["result"] = "historical-backfill-complete-and-idempotent"
    else:
        report["result"] = "dry-run-complete"
    if args.report is not None:
        write_json(args.report, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report["failure"] is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
