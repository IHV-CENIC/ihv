"""Apply or replay a verified Dragino numeric history artifact in InfluxDB.

This module is the destructive boundary for the recovery workflow. It verifies the persisted
report state and artifact digest before deleting measurements, writing batches, or replaying an
already-applied artifact through native replication.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import timedelta
import gzip
import hashlib
import json
from pathlib import Path
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode

from dashboard.influxdb.write_transport import post_payload, write_bucket_lines
from scripts.json_helpers import load_json_object
from scripts.time_helpers import (
    format_aware_rfc3339,
    parse_aware_rfc3339_utc,
    utc_now_iso,
)


@dataclass(frozen=True)
class DraginoMutationSettings:
    """Configure guarded InfluxDB artifact mutation and replay.

    Attributes:
        influx_url: Primary InfluxDB URL used for artifact writes.
        standby_url: Standby InfluxDB URL included in measurement deletion.
        org: InfluxDB organization name.
        bucket: Destination InfluxDB bucket.
        batch_lines: Maximum artifact lines written per request.
        delete_timeout: Per-measurement deletion timeout in seconds.
        output: Persisted gzip line-protocol artifact.
        report: Persisted materialization/apply report guarding the selected mode.
    """

    influx_url: str
    standby_url: str
    org: str
    bucket: str
    batch_lines: int
    delete_timeout: int
    output: Path
    report: Path


def _verified_report(
    settings: DraginoMutationSettings,
    *,
    expected_applied: bool,
) -> dict[str, Any]:
    """Load the expected workflow state and verify its artifact digest."""

    report = load_json_object(settings.report)
    if report.get("apply") is not expected_applied:
        state = "applied materialization" if expected_applied else "unapplied materialization"
        raise ValueError(f"rebuild report is not an {state}")
    if hashlib.sha256(settings.output.read_bytes()).hexdigest() != report.get(
        "artifact_sha256"
    ):
        raise ValueError("numeric rebuild artifact hash mismatch")
    return report


def _write_artifact(
    settings: DraginoMutationSettings,
    token: str,
    *,
    base_url: str,
) -> tuple[int, Counter[int]]:
    """Stream the verified artifact to one InfluxDB write endpoint."""

    write_statuses: Counter[int] = Counter()
    written = 0
    batch: list[bytes] = []

    def write_batch(lines: list[bytes]) -> None:
        """Write one gzip artifact batch and count the lines that landed."""

        nonlocal written
        status = write_bucket_lines(
            base_url,
            token=token,
            org=settings.org,
            bucket=settings.bucket,
            payload=b"".join(lines),
            timeout=120,
            description="numeric rebuild write",
        )
        write_statuses[status] += 1
        written += len(lines)

    with gzip.open(settings.output, "rb") as source:
        for line in source:
            batch.append(line)
            if len(batch) < settings.batch_lines:
                continue
            write_batch(batch)
            batch = []
        if batch:
            write_batch(batch)
    return written, write_statuses


def apply_numeric_history(
    settings: DraginoMutationSettings,
    token: str,
) -> dict[str, Any]:
    """Delete exact measurements from both replicas and load verified numeric history.

    Args:
        settings: Destructive endpoint, artifact, batching, and report settings.
        token: InfluxDB token authorized for the selected deletes and primary writes.

    Returns:
        Applied report with deletion and write evidence.

    Raises:
        ValueError: If the report is already applied, the hash/count/schema guard fails, or an
            InfluxDB mutation does not return HTTP 204.
        OSError: If the report or artifact cannot be read.
    """

    report = _verified_report(settings, expected_applied=False)
    measurements = report.get("measurements")
    if not isinstance(measurements, dict) or not measurements:
        raise ValueError("numeric rebuild report has no measurements")

    delete_statuses = _delete_measurements(
        settings,
        token,
        measurements=measurements,
        window_start=str(report["window_start"]),
        window_end=str(report["window_end"]),
    )
    written, write_statuses = _write_artifact(
        settings,
        token,
        base_url=settings.influx_url,
    )
    if written != report["line_count"]:
        raise ValueError(f"wrote {written} lines, expected {report['line_count']}")
    report.update(
        {
            "apply": True,
            "applied_at": utc_now_iso(),
            "delete_statuses": delete_statuses,
            "written_line_count": written,
            "write_http_statuses": {
                str(status): count for status, count in sorted(write_statuses.items())
            },
        }
    )
    return report


def _delete_measurements(
    settings: DraginoMutationSettings,
    token: str,
    *,
    measurements: Mapping[str, Any],
    window_start: str,
    window_end: str,
) -> dict[str, dict[str, int]]:
    """Delete every rebuilt measurement from both replicas before the reload.

    Both replicas are cleared before anything is written, so a reload that stops part
    way can never leave a primary and a standby that disagree about which rows exist.
    The stop bound is pushed one millisecond past the window end, because the delete
    range is exclusive while the rebuilt window is not.

    Args:
        settings: Destructive endpoint and timeout settings.
        token: InfluxDB token authorized for the deletes.
        measurements: Measurement names the report rebuilt.
        window_start: Inclusive window start in RFC 3339 form.
        window_end: Inclusive window end in RFC 3339 form.

    Returns:
        The accepted delete status for each measurement on each replica.

    Raises:
        ValueError: If either replica refuses a delete.
    """

    delete_query = urlencode({"org": settings.org, "bucket": settings.bucket})
    stop = format_aware_rfc3339(
        parse_aware_rfc3339_utc(window_end) + timedelta(milliseconds=1)
    )
    statuses: dict[str, dict[str, int]] = defaultdict(dict)
    for measurement in sorted(measurements):
        body = json.dumps(
            {
                "start": window_start,
                "stop": stop,
                "predicate": f'_measurement="{measurement}"',
            }
        ).encode()
        for label, base_url in (
            ("primary", settings.influx_url),
            ("standby", settings.standby_url),
        ):
            statuses[measurement][label] = _delete_from_replica(
                base_url,
                token,
                body=body,
                query=delete_query,
                label=label,
                measurement=measurement,
                timeout=settings.delete_timeout,
            )
    return statuses


def _delete_from_replica(
    base_url: str,
    token: str,
    *,
    body: bytes,
    query: str,
    label: str,
    measurement: str,
    timeout: int,
) -> int:
    """Delete one measurement from one replica and require an accepted response.

    Progress is printed on both sides of the request, so an operator watching a long
    destructive run can tell a slow delete from a stalled one.

    Args:
        base_url: Replica base URL.
        token: InfluxDB token authorized for the delete.
        body: Encoded delete predicate and range.
        query: Encoded organization and bucket query string.
        label: Replica name used in the log lines and the failure.
        measurement: Measurement being deleted.
        timeout: Request timeout in seconds.

    Returns:
        The accepted response status.

    Raises:
        ValueError: If the replica refuses the delete.
    """

    print(f"deleting {measurement} from {label}", flush=True)
    response = post_payload(
        f"{base_url.rstrip('/')}/api/v2/delete?{query}",
        token=token,
        payload=body,
        content_type="application/json",
        timeout=timeout,
    )
    if response.status != 204:
        message = response.body.decode(errors="replace")[:500]
        raise ValueError(f"{label} delete {measurement} returned {response.status}: {message}")
    print(f"deleted {measurement} from {label}: HTTP {response.status}", flush=True)
    return response.status


def replay_numeric_history(
    settings: DraginoMutationSettings,
    token: str,
) -> dict[str, Any]:
    """Replay an applied artifact after repairing native direct replication.

    Args:
        settings: Primary endpoint, artifact, batching, and applied-report settings.
        token: InfluxDB token authorized to write the primary bucket.

    Returns:
        Applied report augmented with direct-replication replay evidence.

    Raises:
        ValueError: If the report is not applied, the hash/count guard fails, or InfluxDB
            rejects a batch.
        OSError: If the report or artifact cannot be read.
    """

    report = _verified_report(settings, expected_applied=True)
    written, statuses = _write_artifact(settings, token, base_url=settings.influx_url)
    if written != report["line_count"]:
        raise ValueError(f"replayed {written} lines, expected {report['line_count']}")
    report["direct_replication_replay"] = {
        "replayed_at": utc_now_iso(),
        "written_line_count": written,
        "write_http_statuses": {
            str(status): count for status, count in sorted(statuses.items())
        },
    }
    return report
