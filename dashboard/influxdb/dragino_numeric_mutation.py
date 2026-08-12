"""Apply or replay a verified Dragino numeric history artifact in InfluxDB.

This module is the destructive boundary for the recovery workflow. It verifies the persisted
report state and artifact digest before deleting measurements, writing batches, or replaying an
already-applied artifact through native replication.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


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


def _post(
    base_url: str,
    token: str,
    path: str,
    body: bytes,
    content_type: str,
    timeout: int,
) -> tuple[int, bytes]:
    """Issue one authenticated mutation and retain an error body for diagnosis."""

    request = Request(
        f"{base_url.rstrip('/')}{path}",
        data=body,
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": content_type,
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def _verified_report(
    settings: DraginoMutationSettings,
    *,
    expected_applied: bool,
) -> dict[str, Any]:
    """Load the expected workflow state and verify its artifact digest."""

    report = json.loads(settings.report.read_text(encoding="utf-8"))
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

    write_query = urlencode(
        {"org": settings.org, "bucket": settings.bucket, "precision": "ns"}
    )
    write_statuses: Counter[int] = Counter()
    written = 0
    batch: list[bytes] = []
    with gzip.open(settings.output, "rb") as source:
        for line in source:
            batch.append(line)
            if len(batch) < settings.batch_lines:
                continue
            status, response_body = _post(
                base_url,
                token,
                f"/api/v2/write?{write_query}",
                b"".join(batch),
                "text/plain; charset=utf-8",
                120,
            )
            if status != 204:
                message = response_body.decode(errors="replace")[:500]
                raise ValueError(f"numeric rebuild write returned {status}: {message}")
            write_statuses[status] += 1
            written += len(batch)
            batch = []
        if batch:
            status, response_body = _post(
                base_url,
                token,
                f"/api/v2/write?{write_query}",
                b"".join(batch),
                "text/plain; charset=utf-8",
                120,
            )
            if status != 204:
                message = response_body.decode(errors="replace")[:500]
                raise ValueError(f"numeric rebuild write returned {status}: {message}")
            write_statuses[status] += 1
            written += len(batch)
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
    delete_query = urlencode({"org": settings.org, "bucket": settings.bucket})
    delete_statuses: dict[str, dict[str, int]] = defaultdict(dict)
    stop = (
        (
            datetime.fromisoformat(str(report["window_end"]).replace("Z", "+00:00"))
            + timedelta(milliseconds=1)
        )
        .isoformat()
        .replace("+00:00", "Z")
    )
    for measurement in sorted(measurements):
        body = json.dumps(
            {
                "start": report["window_start"],
                "stop": stop,
                "predicate": f'_measurement="{measurement}"',
            }
        ).encode()
        for label, base_url in (
            ("primary", settings.influx_url),
            ("standby", settings.standby_url),
        ):
            print(f"deleting {measurement} from {label}", flush=True)
            status, response_body = _post(
                base_url,
                token,
                f"/api/v2/delete?{delete_query}",
                body,
                "application/json",
                settings.delete_timeout,
            )
            if status != 204:
                message = response_body.decode(errors="replace")[:500]
                raise ValueError(f"{label} delete {measurement} returned {status}: {message}")
            delete_statuses[measurement][label] = status
            print(f"deleted {measurement} from {label}: HTTP {status}", flush=True)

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
            "applied_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "delete_statuses": delete_statuses,
            "written_line_count": written,
            "write_http_statuses": {
                str(status): count for status, count in sorted(write_statuses.items())
            },
        }
    )
    return report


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
        "replayed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "written_line_count": written,
        "write_http_statuses": {
            str(status): count for status, count in sorted(statuses.items())
        },
    }
    return report
