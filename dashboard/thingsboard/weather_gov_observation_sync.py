"""Archive a rolling Weather.gov station window in a ThingsBoard reference device.

This package command composes the direct Weather.gov observation source with the
device-scoped ThingsBoard telemetry sink. It retains only argument parsing, window selection,
reporting, and process exit ownership.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import os

from dashboard.thingsboard.thingsboard_device_telemetry import (
    upload_telemetry as _upload_telemetry,
)
from dashboard.thingsboard.weather_gov_observations import (
    fetch_station_observations as _fetch_station_observations,
)
from dashboard.thingsboard.weather_gov_observations import (
    format_utc_timestamp as _format_utc_timestamp,
)
from dashboard.thingsboard.weather_gov_station import (
    REFERENCE_STATION_ID as _REFERENCE_STATION_ID,
)
from dashboard.thingsboard.weather_gov_telemetry import (
    HUMIDITY_KEY as _HUMIDITY_KEY,
)
from dashboard.thingsboard.weather_gov_telemetry import (
    TEMPERATURE_KEY as _TEMPERATURE_KEY,
)
from dashboard.thingsboard.weather_gov_telemetry import (
    observation_telemetry_records as _observation_telemetry_records,
)
from scripts.json_helpers import emit_json_report
from scripts.time_helpers import parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc


DEFAULT_LOOKBACK_DAYS = 8
DEFAULT_WRITE_BATCH_SIZE = 5
DEFAULT_WRITE_BATCH_DELAY_SECONDS = 2.0


def _parse_timestamp(value: str) -> datetime:
    """Parse one timezone-aware ISO timestamp accepted by the CLI.

    Args:
        value: ISO-8601 timestamp, optionally ending in ``Z``.

    Returns:
        Parsed timezone-aware UTC timestamp.

    Raises:
        argparse.ArgumentTypeError: If the timestamp omits its timezone.
        ValueError: If the value is not a valid ISO timestamp.
    """

    try:
        return _parse_aware_rfc3339_utc(value)
    except ValueError as exc:
        if str(exc) == "timestamps must include a timezone":
            raise argparse.ArgumentTypeError("timestamp must include a timezone") from exc
        raise


def main() -> int:
    """Fetch a recent station window and optionally archive it in ThingsBoard.

    Returns:
        Zero after printing the JSON run report.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--station", default=_REFERENCE_STATION_ID)
    parser.add_argument("--start", type=_parse_timestamp)
    parser.add_argument("--end", type=_parse_timestamp)
    parser.add_argument("--lookback-days", type=int, default=DEFAULT_LOOKBACK_DAYS)
    parser.add_argument("--write-batch-size", type=int, default=DEFAULT_WRITE_BATCH_SIZE)
    parser.add_argument(
        "--write-batch-delay-seconds",
        type=float,
        default=DEFAULT_WRITE_BATCH_DELAY_SECONDS,
    )
    parser.add_argument(
        "--thingsboard-url",
        default=os.environ.get("THINGSBOARD_URL", ""),
    )
    parser.add_argument(
        "--access-token",
        default=os.environ.get("THINGSBOARD_DEVICE_TOKEN", ""),
        help="ThingsBoard device token; prefer THINGSBOARD_DEVICE_TOKEN",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.lookback_days < 1:
        parser.error("--lookback-days must be positive")
    if args.write_batch_size < 1:
        parser.error("--write-batch-size must be positive")
    if args.write_batch_delay_seconds < 0:
        parser.error("--write-batch-delay-seconds must be non-negative")

    end = args.end or datetime.now(timezone.utc)
    start = args.start or end - timedelta(days=args.lookback_days)
    observations = _fetch_station_observations(args.station, start=start, end=end)
    records = _observation_telemetry_records(observations)
    field_counts = {
        key: sum(key in record["values"] for record in records)
        for key in (_TEMPERATURE_KEY, _HUMIDITY_KEY)
    }
    written = 0
    if not args.dry_run:
        written = _upload_telemetry(
            thingsboard_url=args.thingsboard_url,
            access_token=args.access_token,
            records=records,
            batch_size=args.write_batch_size,
            batch_delay_seconds=args.write_batch_delay_seconds,
        )
    report = {
        "stationId": args.station,
        "requestedStart": _format_utc_timestamp(start),
        "requestedEnd": _format_utc_timestamp(end),
        "observations": len(observations),
        "telemetryRecords": len(records),
        "fieldCounts": field_counts,
        "oldestObservation": (
            datetime.fromtimestamp(records[0]["ts"] / 1000, tz=timezone.utc).isoformat()
            if records
            else None
        ),
        "newestObservation": (
            datetime.fromtimestamp(records[-1]["ts"] / 1000, tz=timezone.utc).isoformat()
            if records
            else None
        ),
        "written": written,
        "writeBatchSize": args.write_batch_size,
        "writeBatchDelaySeconds": args.write_batch_delay_seconds,
        "dryRun": args.dry_run,
    }
    emit_json_report(report, sort_keys=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
