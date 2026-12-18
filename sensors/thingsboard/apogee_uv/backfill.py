"""Coordinate dry-run-first Apogee SU-221 historical replay.

This command validates operator policy, resolves replay boundaries, persists progress, and
proves applied runs idempotent through the direct bounded replay owner.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from functools import partial
from pathlib import Path
import time
from typing import Any

from sensors.thingsboard.apogee_uv.replay_execution import (
    ApogeeBackfillSettings,
    backfill_apogee_uv,
)
from sensors.thingsboard.apogee_uv.replay_sources import (
    first_raw_timestamp,
)
from sensors.inventory.apogee_uv_contract import THINGSBOARD_DEVICE_NAME
from sensors.thingsboard.thingsboard_auth import load_authenticated_session
from sensors.thingsboard.thingsboard_reference_device import require_device_id
from common.io.json_helpers import emit_json_report, write_json
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def build_parser() -> argparse.ArgumentParser:
    """Build the dry-run-first replay command parser.

    Returns:
        Parser for replay boundaries, batching, retry policy, and report output.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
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
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Resolve current boundaries and execute one replay pass.

    Args:
        args: Validated command arguments.
        apply: Whether to write planned records.
        report_callback: Optional durable progress checkpoint.

    Returns:
        Credential-free replay report.
    """

    session = load_authenticated_session(args.config)
    current_device_id = require_device_id(session, device_name=THINGSBOARD_DEVICE_NAME)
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
        settings=ApogeeBackfillSettings(
            chunk_ms=int(args.chunk_hours * 60 * 60 * 1000),
            write_batch_size=args.write_batch_size,
            max_write_attempts=args.max_write_attempts,
            write_retry_delay_seconds=args.write_retry_delay_seconds,
            apply=apply,
        ),
        report_callback=report_callback,
    )


def _validate_args(args: argparse.Namespace) -> None:
    """Reject unsafe replay, batching, retry, and report arguments.

    Args:
        args: Parsed command arguments.

    Raises:
        ValueError: If a numeric policy is invalid or apply mode lacks a report path.
    """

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


def _verify_applied_report(args: argparse.Namespace, report: dict[str, Any]) -> None:
    """Attach a bounded dry-run proof that a completed apply is idempotent.

    Args:
        args: Validated apply command arguments.
        report: Mutable completed apply report.

    Side Effects:
        Adds post-apply verification and marks residual missing records as failure.
    """

    if not args.apply or not report["complete"]:
        return
    verification_args = argparse.Namespace(**vars(args))
    verification_args.start_ts = report["start_ts"]
    verification_args.end_ts = report["end_ts"]
    report["post_apply_verification"] = _run(verification_args, apply=False)
    if report["post_apply_verification"]["records_needing_backfill"] != 0:
        report["failure"] = "Post-apply verification still found missing records"
        report["complete"] = False


def _result_name(report: dict[str, Any], *, apply: bool) -> str:
    """Return the stable command result label for final report state.

    Args:
        report: Final replay report state.
        apply: Whether this was an applying pass.

    Returns:
        Stable failure, dry-run, or completed-apply result label.
    """

    if report["failure"] is not None:
        return "failed"
    if apply:
        return "historical-backfill-complete-and-idempotent"
    return "dry-run-complete"


def main() -> int:
    """Plan or apply the replay and prove an applied run is idempotent.

    Returns:
        Zero for a successful plan or apply, or one for a reported replay failure.

    Raises:
        ValueError: If replay, batching, retry, or report arguments are unsafe.
    """

    args = build_parser().parse_args()
    _validate_args(args)
    checkpoint = (
        partial(write_json, args.report, create_parents=True, sort_keys=True)
        if args.apply and args.report is not None
        else None
    )

    report = _run(
        args,
        apply=args.apply,
        report_callback=checkpoint,
    )
    _verify_applied_report(args, report)
    report["result"] = _result_name(report, apply=args.apply)
    emit_json_report(report, output_path=args.report)
    return 1 if report["failure"] is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
