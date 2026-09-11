"""Save an instant or range Prometheus query response as historical JSON data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


def main(argv: list[str] | None = None) -> int:
    """Validate query options before reading Prometheus or writing a report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", required=True, help="PromQL expression")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--url", default="https://prometheus.nrp-nautilus.io")
    parser.add_argument("--start", help="Range start: Unix timestamp or RFC 3339")
    parser.add_argument("--end", help="Range end: Unix timestamp or RFC 3339")
    parser.add_argument("--step", default="60", help="Range resolution in seconds or duration")
    parser.add_argument("--timeout", type=int, default=60, help="HTTP timeout in seconds")
    args = parser.parse_args(argv)
    if (args.start is None) != (args.end is None):
        parser.error("--start and --end must be supplied together")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    parameters = {"query": args.query}
    endpoint = "query"
    if args.start is not None:
        parameters.update(start=args.start, end=args.end, step=args.step)
        endpoint = "query_range"
    url = f"{args.url.rstrip('/')}/api/v1/{endpoint}?{urlencode(parameters)}"
    with urlopen(url, timeout=args.timeout) as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise ValueError("Prometheus API did not return success")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Saved Prometheus response to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
