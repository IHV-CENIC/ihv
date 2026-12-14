#!/usr/bin/env python3
"""Persist the Mac Studio nightly-upload stage for independent watchdog checks."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import os
from pathlib import Path

from common.io.json_helpers import write_json_object_atomically
from common.values.time_helpers import parse_aware_rfc3339_utc, utc_now_iso


STATUSES = ("running", "ok", "failing")


def write_state(
    path: Path,
    *,
    status: str,
    stage: str,
    run_started_at: str,
    stage_started_at: str,
    pid: int,
    reason: str,
) -> None:
    """Atomically publish one credential-free nightly-upload observation.

    Args:
        path: Internal-disk state file read by the Mac archive watchdog.
        status: Current run status: ``running``, ``ok``, or ``failing``.
        stage: Stable stage name such as ``pre-upload-reconcile`` or ``upload``.
        run_started_at: Timezone-qualified start of the complete nightly run.
        stage_started_at: Timezone-qualified start of the current stage.
        pid: Wrapper process identifier used for operator diagnostics.
        reason: Credential-free stage detail or failure reason.
    """

    if status not in STATUSES:
        raise ValueError(f"unsupported nightly-upload status: {status}")
    if not stage.strip():
        raise ValueError("nightly-upload stage must not be empty")
    parse_aware_rfc3339_utc(run_started_at)
    parse_aware_rfc3339_utc(stage_started_at)
    write_json_object_atomically(
        path,
        {
            "version": 1,
            "status": status,
            "stage": stage,
            "run_started_at": run_started_at,
            "stage_started_at": stage_started_at,
            "updated_at": utc_now_iso(),
            "pid": pid,
            "reason": reason,
        },
        parent_mode=0o700,
        file_mode=0o600,
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse the wrapper-owned state update arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-file", type=Path, required=True)
    parser.add_argument("--status", choices=STATUSES, required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--run-started-at", required=True)
    parser.add_argument("--stage-started-at", required=True)
    parser.add_argument("--pid", type=int, default=os.getppid())
    parser.add_argument("--reason", default="")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Write one state transition and return success."""

    args = parse_args(argv)
    write_state(
        args.state_file.expanduser(),
        status=args.status,
        stage=args.stage,
        run_started_at=args.run_started_at,
        stage_started_at=args.stage_started_at,
        pid=args.pid,
        reason=args.reason,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
