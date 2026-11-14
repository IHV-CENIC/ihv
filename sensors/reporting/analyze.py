"""Build auditable tables from a frozen public sensor snapshot."""

import argparse
import json
from pathlib import Path

from sensors.reporting.data import analyze_snapshot


def main() -> None:
    """Run the configured aggregation and event comparisons."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minimum-daily-hours", type=int, default=18)
    parser.add_argument("--dry-gap-hours", type=float, default=6)
    parser.add_argument("--minimum-event-mm", type=float, default=1)
    args = parser.parse_args()
    result = analyze_snapshot(
        args.snapshot,
        args.output,
        minimum_daily_hours=args.minimum_daily_hours,
        dry_gap_hours=args.dry_gap_hours,
        minimum_event_mm=args.minimum_event_mm,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
