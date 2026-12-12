"""Coordinate PurpleAir history download, replay, live-tail restore, and reporting.

Historical record adaptation and two-sink replay belong to
:mod:`sensors.purpleair.historical.replay`; ThingsBoard-to-Influx live-tail recovery belongs
to :mod:`sensors.purpleair.historical.live_tail`. This module retains CLI dispatch, report
composition, and the decision to persist durable evidence through the shared atomic owner.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import time

from sensors.purpleair.historical import live_tail as historical_live_tail
from sensors.purpleair.historical import replay as historical_replay
from sensors.purpleair.environment import load_environment_file, load_environment_value
from sensors.purpleair.historical.cache import (
    cache_summary,
    load_history_cache,
)
from sensors.purpleair.historical.request_plan import (
    FIRST_LIVE_TIMESTAMP,
    SENSOR_CREATED_TIMESTAMP,
    plan_history_windows,
)
from sensors.purpleair.historical.source import download_history
from sensors.purpleair.source import DEFAULT_SENSOR_INDEX
from common.io.json_helpers import (
    emit_json_report,
    load_json_object,
    write_json_object_atomically,
)
from k8s.runtime.incluster_runtime import require_incluster_runtime
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


DEFAULT_CACHE_PATH = Path("tmp/purpleair-history-cache.json")
DEFAULT_REPORT_PATH = Path("tmp/tasks/sensors/purpleair/evidence/historical_backfill.json")
DEFAULT_RUNTIME_ENV_PATH = Path("tmp/purpleair.env")
DEFAULT_API_ENV_PATH = Path(".env")
DEFAULT_THINGSBOARD_CONFIG = THINGSBOARD_CREDENTIALS_PATH


def main() -> int:
    """Preview, download, apply, or restore the canonical PurpleAir historical replay.

    Returns:
        Zero after the selected plan or operation completes successfully.
    """

    require_incluster_runtime("PurpleAir historical replay")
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
        write_json_object_atomically(args.cache, payload)
        emit_json_report(
            {**cache_summary(payload), "cache": str(args.cache)},
            sort_keys=False,
        )
        return 0
    if args.apply:
        payload = load_history_cache(args.cache, sensor_index=args.sensor_index)
        report = historical_replay.apply_backfill(
            cache=payload,
            runtime=load_environment_file(args.runtime_env),
            influxdb_url=args.influxdb_url,
        )
        write_json_object_atomically(args.report, report)
        emit_json_report({**report, "report": str(args.report)}, sort_keys=False)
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
        report = load_json_object(args.report)
        report.update(live_report)
        write_json_object_atomically(args.report, report)
        emit_json_report({**live_report, "report": str(args.report)}, sort_keys=False)
        return 0

    emit_json_report(
        {
            "apply": False,
            "download": False,
            "sensorIndex": args.sensor_index,
            "cache": str(args.cache),
            "report": str(args.report),
            "windows": [window.__dict__ for window in windows],
        },
        sort_keys=False,
    )
    return 0


__all__ = [
    "DEFAULT_API_ENV_PATH",
    "DEFAULT_CACHE_PATH",
    "DEFAULT_REPORT_PATH",
    "DEFAULT_RUNTIME_ENV_PATH",
    "DEFAULT_THINGSBOARD_CONFIG",
    "main",
]


if __name__ == "__main__":
    raise SystemExit(main())
