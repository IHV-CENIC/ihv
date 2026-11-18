"""Check recent Sage destination records and emit a summary without sensor values."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import hashlib
from http.client import HTTPException
import json
import math
import subprocess
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API_URL = "https://data.sagecontinuum.org/api/v1/query"
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
SOURCE_IDENTITY = ("devEui", "deviceName", "deduplicationId")


def _fetch_worker() -> None:
    """Return bounded HTTP bytes through a private pipe for the deadline-owning parent."""
    request_data = json.load(sys.stdin)
    request = Request(
        request_data["api_url"],
        data=json.dumps(request_data["query"]).encode(),
        headers={"Content-Type": "application/json"},
    )
    metadata: dict[str, Any] = {}
    raw = b""
    try:
        with urlopen(request, timeout=20) as response:
            metadata = {
                "http_status": response.status,
                "content_length": response.headers.get("Content-Length"),
            }
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        metadata = {"http_status": error.code, "failure": "http_error"}
        error.close()
    except (URLError, TimeoutError, OSError, HTTPException, ValueError):
        metadata = {"failure": "transport_error"}
    sys.stdout.buffer.write(json.dumps(metadata).encode() + b"\n" + raw)


def check_delivery(
    api_url: str, vsn: str, task: str, plugin: str | None, timeout_seconds: float = 20
) -> dict[str, Any]:
    """Read a two-minute app cohort and return bounded, value-free delivery evidence.

    Args:
        api_url: Sage query endpoint, or a local HTTP test endpoint.
        vsn: Expected node identity.
        task: Expected application task.
        plugin: Required exact image reference, when release identity matters.
        timeout_seconds: Wall-clock deadline for the complete HTTP worker.

    Returns:
        A JSON-compatible report. A pass requires fresh matching app records with
        source identity. HTTP success and unrelated node records cannot qualify it.
    """
    now = datetime.now(timezone.utc)
    window_end = now.replace(microsecond=0)
    window_start = window_end - timedelta(minutes=2)
    query = {
        "start": window_start.isoformat().replace("+00:00", "Z"),
        "end": window_end.isoformat().replace("+00:00", "Z"),
        "filter": {"vsn": vsn, "task": task},
    }
    report: dict[str, Any] = {
        "observed_at": now.isoformat(),
        "query": query,
        "expected_plugin": plugin,
        "http_status": None,
        "records": 0,
        "records_with_units": 0,
        "latest_timestamp": None,
        "oldest_timestamp": None,
        "failures": [],
        "status": "fail",
    }
    try:
        worker = subprocess.run(
            [
                sys.executable,
                "-m",
                __spec__.name if __spec__ else "dev.checks.check_sage_delivery",
                "--_fetch",
            ],
            input=json.dumps({"api_url": api_url, "query": query}).encode(),
            capture_output=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        report["failures"] = ["request_deadline"]
        return report
    except OSError:
        report["failures"] = ["transport_error"]
        return report
    if worker.returncode != 0:
        report["failures"] = ["transport_error"]
        return report
    metadata_raw, _, raw = worker.stdout.partition(b"\n")
    try:
        metadata = json.loads(metadata_raw)
        report["http_status"] = metadata.get("http_status")
        if metadata.get("failure"):
            report["failures"] = [metadata["failure"]]
            return report
        content_length = metadata.get("content_length")
        if (
            len(raw) <= MAX_RESPONSE_BYTES
            and content_length is not None
            and len(raw) < int(content_length)
        ):
            report["failures"] = ["transport_error"]
            return report
    except (ValueError, AttributeError):
        report["failures"] = ["transport_error"]
        return report
    report["body_bytes"] = len(raw)
    report["body_sha256"] = hashlib.sha256(raw).hexdigest()
    if len(raw) > MAX_RESPONSE_BYTES:
        report["failures"] = ["response_too_large"]
        return report
    if report["http_status"] != 200:
        report["failures"] = ["http_error"]
        return report
    failures: Counter[str] = Counter()
    timestamps = []
    try:
        for line in raw.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("meta"), dict)
                or not isinstance(row.get("name"), str)
                or not row["name"]
                or not isinstance(row.get("value"), (str, int, float, bool))
                or (isinstance(row.get("value"), float) and not math.isfinite(row["value"]))
            ):
                raise ValueError("Invalid measurement envelope")
            meta = row["meta"]
            report["records"] += 1
            if meta.get("vsn") != vsn or meta.get("task") != task:
                failures["unexpected_target"] += 1
            if plugin is not None and meta.get("plugin") != plugin:
                failures["unexpected_plugin"] += 1
            if (
                any(
                    not isinstance(meta.get(key), str) or not meta[key]
                    for key in SOURCE_IDENTITY
                )
                or isinstance(meta.get("fCnt"), bool)
                or not isinstance(meta.get("fCnt"), (str, int))
                or not str(meta["fCnt"]).isdigit()
            ):
                failures["missing_source_identity"] += 1
            report["records_with_units"] += bool(meta.get("units"))
            try:
                timestamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                if timestamp.tzinfo is None or not (window_start <= timestamp <= window_end):
                    raise ValueError("Timestamp outside the requested window")
                timestamps.append(timestamp)
            except (KeyError, TypeError, AttributeError, ValueError):
                failures["invalid_timestamp"] += 1
    except (ValueError, UnicodeError):
        failures["invalid_response"] += 1
    if not report["records"] and not failures:
        failures["no_application_records"] += 1
    if timestamps:
        report["latest_timestamp"] = max(timestamps).isoformat()
        report["oldest_timestamp"] = min(timestamps).isoformat()
    report["failures"] = sorted(failures)
    report["failure_counts"] = dict(failures)
    report["status"] = "fail" if failures else "pass"
    return report


def main(argv: list[str] | None = None) -> int:
    """Run one bounded readback and return nonzero when delivery is unqualified."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default=API_URL)
    parser.add_argument("--vsn", default="H02A")
    parser.add_argument("--task", default="ihv-cenic-chirpstack-devices")
    parser.add_argument("--plugin", help="Require this exact published image reference.")
    parser.add_argument("--timeout-seconds", type=float, default=20)
    args = parser.parse_args(argv)
    if not math.isfinite(args.timeout_seconds) or args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be finite and positive")
    report = check_delivery(
        args.api_url, args.vsn, args.task, args.plugin, args.timeout_seconds
    )
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--_fetch"]:
        _fetch_worker()
    else:
        raise SystemExit(main())
