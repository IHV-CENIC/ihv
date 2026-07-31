"""Apply or roll back snapshot-verified ATMOS 41 air-temperature corrections."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
from typing import Any

from dashboard.thingsboard.atmos41_temperature_correction_execution import (
    execute_temperature_correction_plan,
)
from dashboard.thingsboard.atmos41_temperature_correction_planning import (
    build_temperature_correction_plan,
)
from dashboard.thingsboard.thingsboard_api import load_authenticated_session
from scripts.json_helpers import (
    load_json_object,
    write_json_object_atomically,
)


def build_parser() -> argparse.ArgumentParser:
    """Build the snapshot-bound correction command parser.

    Returns:
        Parser for dry-run, apply, rollback, write policy, and durable report options.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", action="store_true")
    action.add_argument(
        "--rollback",
        action="store_true",
        help="Restore the original stored values from the source snapshot.",
    )
    parser.add_argument("--write-batch-size", type=int, default=500)
    parser.add_argument("--max-write-attempts", type=int, default=3)
    parser.add_argument("--write-retry-delay-seconds", type=float, default=1)
    return parser


def main() -> int:
    """Validate the snapshot, persist recovery data, and execute the requested action.

    Returns:
        Zero after a complete dry run or write, or one for an incomplete or failed execution.
    """

    args = build_parser().parse_args()
    snapshot_bytes = args.snapshot.read_bytes()
    audit = load_json_object(args.snapshot)
    plan = build_temperature_correction_plan(audit, rollback=args.rollback)
    session = load_authenticated_session(args.config)

    def report_callback(report: dict[str, Any]) -> None:
        """Bind progress and recovery records to the exact source snapshot.

        Args:
            report: Mutable execution report to persist atomically.
        """

        report["sourceSnapshot"] = str(args.snapshot)
        report["sourceSnapshotSha256"] = hashlib.sha256(snapshot_bytes).hexdigest()
        report["generatedAt"] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        write_json_object_atomically(args.report, report)

    report = execute_temperature_correction_plan(
        session,
        plan,
        apply=args.apply or args.rollback,
        write_batch_size=args.write_batch_size,
        max_write_attempts=args.max_write_attempts,
        write_retry_delay_seconds=args.write_retry_delay_seconds,
        report_callback=report_callback,
    )
    summary = {key: value for key, value in report.items() if key != "inverseRecords"}
    print(json.dumps(summary, indent=2))
    return 1 if report["failure"] is not None or not report["complete"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
