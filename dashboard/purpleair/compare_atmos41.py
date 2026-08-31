"""Compare seven days of PurpleAir estimates with proximal ATMOS 41 telemetry."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import time

from dashboard.purpleair import thingsboard_device as _device_profile
from dashboard.purpleair.atmos41_comparison import build_comparison_report
from dashboard.purpleair.atmos41_comparison_series import timeseries_values
from dashboard.thingsboard import thingsboard_reference_device as _reference_device
from dashboard.thingsboard.gdd_daily_contract import ATMOS41_DEVICE_ID
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries
from scripts.json_helpers import emit_json_report, write_json
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


DEFAULT_INTERVAL_MS = 30 * 60 * 1000
DEFAULT_OUTPUT = Path("dashboard/purpleair/reconciliation/atmos41_comparison.json")


def main() -> int:
    """Read aligned live windows and write the credential-free comparison report.

    Returns:
        Zero after writing the requested PurpleAir/ATMOS 41 comparison report.

    Raises:
        ValueError: If the PurpleAir reference device is not provisioned.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
    )
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--interval-ms", type=int, default=DEFAULT_INTERVAL_MS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.days < 1:
        parser.error("--days must be positive")
    if args.interval_ms < 1:
        parser.error("--interval-ms must be positive")

    aligned_end = (int(time.time() * 1000) // args.interval_ms) * args.interval_ms
    start_ts = aligned_end - args.days * 24 * 60 * 60 * 1000
    end_ts = aligned_end - 1
    session = load_authenticated_session(args.config)
    purpleair = _reference_device.find_device(
        session,
        device_name=_device_profile.DEVICE_PROFILE.name,
    )
    if purpleair is None:
        raise ValueError("PurpleAir IHV device does not exist")
    purpleair_device_id = _reference_device.device_id(purpleair)
    sample_limit = args.days * math.ceil(24 * 60 * 60 * 1000 / args.interval_ms) + 1
    purpleair_payload = fetch_timeseries(
        session,
        device_id=purpleair_device_id,
        keys=("temperatureF", "humidityPct"),
        start_ts=start_ts,
        end_ts=end_ts,
        limit=sample_limit,
        aggregation="AVG",
        interval_ms=args.interval_ms,
    )
    atmos41_payload = fetch_timeseries(
        session,
        device_id=ATMOS41_DEVICE_ID,
        keys=("airTemperature", "relativeHumidity"),
        start_ts=start_ts,
        end_ts=end_ts,
        limit=sample_limit,
        aggregation="AVG",
        interval_ms=args.interval_ms,
    )
    report = build_comparison_report(
        purpleair_temperature=timeseries_values(
            purpleair_payload,
            key="temperatureF",
        ),
        purpleair_humidity=timeseries_values(
            purpleair_payload,
            key="humidityPct",
        ),
        atmos41_temperature_c=timeseries_values(
            atmos41_payload,
            key="airTemperature",
        ),
        atmos41_humidity=timeseries_values(
            atmos41_payload,
            key="relativeHumidity",
        ),
        start_ts=start_ts,
        end_ts=end_ts,
        interval_ms=args.interval_ms,
        purpleair_device_id=purpleair_device_id,
        atmos41_device_id=ATMOS41_DEVICE_ID,
    )
    write_json(args.output, report, create_parents=True)
    emit_json_report(report["assessment"], sort_keys=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
