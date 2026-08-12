"""Coordinate PurpleAir history download, replay, live-tail restore, and reporting.

Historical record adaptation and two-sink replay belong to
:mod:`dashboard.purpleair.historical_replay`; ThingsBoard-to-Influx live-tail recovery belongs
to :mod:`dashboard.purpleair.historical_live_tail`. This module retains CLI dispatch and
durable report ownership.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Any

from dashboard.purpleair import historical_live_tail, historical_replay
from dashboard.purpleair.environment import load_environment_file, load_environment_value
from dashboard.purpleair.historical_cache import (
    cache_summary,
    load_history_cache,
    write_history_cache,
)
from dashboard.purpleair.historical_request_plan import (
    FIRST_LIVE_TIMESTAMP,
    SENSOR_CREATED_TIMESTAMP,
    plan_history_windows,
)
from dashboard.purpleair.historical_source import download_history
from dashboard.purpleair.source import DEFAULT_SENSOR_INDEX


DEFAULT_CACHE_PATH = Path("tmp/purpleair-history-cache.json")
DEFAULT_REPORT_PATH = Path("dashboard/purpleair/reconciliation/historical_backfill.json")
DEFAULT_RUNTIME_ENV_PATH = Path("tmp/purpleair.env")
DEFAULT_API_ENV_PATH = Path(".env")
DEFAULT_THINGSBOARD_CONFIG = Path("dashboard/thingsboard-credentials.secret.yaml")


def write_report(path: Path, payload: dict[str, Any]) -> None:
    """Atomically persist one credential-free completed replay report.

    Args:
        path: Destination JSON report path.
        payload: Credential-free replay or verification evidence.

    Side Effects:
        Creates the destination directory and atomically replaces the report.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(f"{json.dumps(payload, indent=2)}\n", encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    """Preview, download, apply, or restore the canonical PurpleAir historical replay.

    Returns:
        Zero after the selected plan or operation completes successfully.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--download", action="store_true")
    action.add_argument("--apply", action="store_true")
    action.add_argument("--restore-live-tail", action="store_true")
    parser.add_argument("--sensor-index", type=int, default=DEFAULT_SENSOR_INDEX)
    parser.add_argument("--start-timestamp", type=int, default=SENSOR_CREATED_TIMESTAMP)
    parser.add_argument("--end-timestamp", type=int, default=FIRST_LIVE_TIMESTAMP)
    parser.add_argument("--api-env", type=Path, default=DEFAULT_API_ENV_PATH)
    parser.add_argument("--runtime-env", type=Path, default=DEFAULT_RUNTIME_ENV_PATH)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--influxdb-url")
    parser.add_argument("--thingsboard-config", type=Path, default=DEFAULT_THINGSBOARD_CONFIG)
    parser.add_argument(
        "--live-start-timestamp-ms", type=int, default=FIRST_LIVE_TIMESTAMP * 1000
    )
    parser.add_argument("--live-end-timestamp-ms", type=int)
    args = parser.parse_args()

    windows = plan_history_windows(
        start_timestamp=args.start_timestamp,
        end_timestamp=args.end_timestamp,
    )
    if args.download:
        payload = download_history(
            api_key=load_environment_value(args.api_env, "PURPLEAIR_API_KEY"),
            sensor_index=args.sensor_index,
            windows=windows,
        )
        write_history_cache(args.cache, payload)
        print(json.dumps({**cache_summary(payload), "cache": str(args.cache)}, indent=2))
        return 0
    if args.apply:
        payload = load_history_cache(args.cache, sensor_index=args.sensor_index)
        report = historical_replay.apply_backfill(
            cache=payload,
            runtime=load_environment_file(args.runtime_env),
            influxdb_url=args.influxdb_url,
        )
        write_report(args.report, report)
        print(json.dumps({**report, "report": str(args.report)}, indent=2))
        return 0
    if args.restore_live_tail:
        runtime = load_environment_file(args.runtime_env)
        live_report = historical_live_tail.restore_live_tail_to_influxdb(
            runtime=runtime,
            thingsboard_config=args.thingsboard_config,
            start_timestamp_ms=args.live_start_timestamp_ms,
            end_timestamp_ms=args.live_end_timestamp_ms or int(time.time() * 1000),
            influxdb_url=args.influxdb_url,
        )
        report = json.loads(args.report.read_text(encoding="utf-8"))
        if not isinstance(report, dict):
            raise ValueError("PurpleAir historical backfill report is not an object")
        report.update(live_report)
        write_report(args.report, report)
        print(json.dumps({**live_report, "report": str(args.report)}, indent=2))
        return 0

    print(
        json.dumps(
            {
                "apply": False,
                "download": False,
                "sensorIndex": args.sensor_index,
                "cache": str(args.cache),
                "report": str(args.report),
                "windows": [window.__dict__ for window in windows],
            },
            indent=2,
        )
    )
    return 0


__all__ = [
    "DEFAULT_API_ENV_PATH",
    "DEFAULT_CACHE_PATH",
    "DEFAULT_REPORT_PATH",
    "DEFAULT_RUNTIME_ENV_PATH",
    "DEFAULT_THINGSBOARD_CONFIG",
    "main",
    "write_report",
]


if __name__ == "__main__":
    raise SystemExit(main())
