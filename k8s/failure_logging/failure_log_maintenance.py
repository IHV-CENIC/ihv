"""Preview log retention and report captured failure bundles from S3."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable, Mapping
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any, cast

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings

if TYPE_CHECKING:
    from mypy_boto3_s3.type_defs import BucketLifecycleConfigurationTypeDef


RULE_ID = "ihv-failure-log-retention"


def retention_configuration(
    rules: list[dict[str, Any]], *, prefix: str, days: int
) -> dict[str, Any]:
    """Preserve existing rules and replace only the owned log-retention rule.

    The fixed log root prevents accidental media expiration. Noncurrent versions
    expire after the same interval. Existing overlapping rules still apply.
    """

    prefix = prefix.strip("/")
    if prefix != "_logs" and not prefix.startswith("_logs/"):
        raise ValueError("Retention requires the _logs prefix")
    if any(part in {"", ".", ".."} for part in prefix.split("/")):
        raise ValueError("Retention requires a valid log prefix")
    if days < 1:
        raise ValueError("Retention days must be positive")
    for rule in rules:
        if rule.get("ID") == RULE_ID and rule.get("Filter") != {"Prefix": prefix + "/"}:
            raise ValueError("The existing retention rule has a different scope")
    retained = [deepcopy(rule) for rule in rules if rule.get("ID") != RULE_ID]
    retained.append(
        {
            "ID": RULE_ID,
            "Status": "Enabled",
            "Filter": {"Prefix": prefix + "/"},
            "Expiration": {"Days": days},
            "NoncurrentVersionExpiration": {"NoncurrentDays": days},
        }
    )
    return {"Rules": retained}


def _folder_time(folder: str) -> datetime | None:
    """Return the time in a bundle folder name, or ``None`` when the name is malformed.

    A folder name is a capture or failure time, such as ``20261208T003148Z``. The failed-Job
    sweeper adds a failed-Pod count to the creation time of a retried Job, such as
    ``20261208T003148Z-failed-pods-1``.
    """
    match = re.fullmatch(r"([0-9]{8}T[0-9]{6}Z)(?:-failed-pods-[0-9]+)?", folder)
    if match is None:
        return None
    try:
        return datetime.strptime(match[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def bundle_metrics(
    objects: Iterable[Mapping[str, Any]], *, prefix: str, now: datetime, window_days: int
) -> dict[str, Any]:
    """Count unique bundle paths in a trailing window, excluding malformed keys.

    Each bundle counts on the day of the time in its folder name. Multiple artifacts count as
    one bundle. Missing uploads and expired bundles cannot contribute to these measurements.
    """

    if window_days < 1:
        raise ValueError("The report window must be positive")
    root = prefix.strip("/") + "/"
    bundles: dict[str, datetime] = {}
    ignored = 0
    for item in objects:
        key = str(item.get("Key", ""))
        parts = key[len(root) :].split("/") if key.startswith(root) else []
        captured = _folder_time(parts[3]) if len(parts) >= 5 and all(parts) else None
        if captured is None:
            ignored += 1
            continue
        bundles["/".join(parts[:4])] = captured
    counts: Counter[str] = Counter()
    for captured in bundles.values():
        if now - timedelta(days=window_days) <= captured <= now:
            counts[captured.date().isoformat()] += 1
    count = sum(counts.values())
    return {
        "generated_at": now.isoformat(),
        "window_days": window_days,
        "retained_bundles": len(bundles),
        "captured_bundles_in_window": count,
        "captured_bundles_per_day": count / window_days,
        "daily_bundles": dict(sorted(counts.items())),
        "ignored_objects": ignored,
    }


def render_report(metrics: Mapping[str, Any]) -> str:
    """Render an offline viewing surface without external assets or scripts."""

    body = html.escape(json.dumps(dict(metrics), indent=2))
    rows = "".join(
        f"<tr><td>{html.escape(str(day))}</td><td>{html.escape(str(count))}</td></tr>"
        for day, count in metrics.get("daily_bundles", {}).items()
    )
    rate = html.escape(str(round(metrics.get("captured_bundles_per_day", 0), 3)))
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<link rel="icon" href="data:,">'
        "<title>Failure bundle rates</title><style>"
        "body{font:18px system-ui;max-width:850px;margin:3rem auto;padding:1rem;"
        "background:#f5f7fa;color:#15253b}pre{background:white;padding:1.5rem;"
        "overflow:auto;border:1px solid #bcc8d6;border-radius:8px}"
        "table{border-collapse:collapse;width:100%;background:white}"
        "td,th{text-align:left;padding:.75rem;border-bottom:1px solid #bcc8d6}"
        "strong{font-size:2rem}</style>"
        "<h1>Failure bundle rates</h1>"
        f"<p><strong>{rate}</strong> captured bundles per day</p>"
        "<p>Captured failures per day, based on unique S3 bundle paths.</p>"
        "<p>This is not the percentage of failed runs. Missing uploads and expired "
        "bundles are absent. Counts use UTC capture dates.</p>"
        "<table><caption>Dates with captures in the selected window</caption>"
        "<tr><th scope=col>UTC date</th><th scope=col>Bundles</th></tr>"
        + rows
        + "</table><details><summary>Snapshot metrics</summary><pre>"
        + body
        + "</pre></details></html>\n"
    )


def main(argv: list[str] | None = None) -> int:
    """Read S3 inventory, save a report, and optionally apply the reviewed retention plan."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retention-days", type=int, required=True)
    parser.add_argument("--window-days", type=int, default=7)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--apply-retention", action="store_true")
    args = parser.parse_args(argv)
    settings = FailureLogUploadSettings.from_environment()
    retention_configuration([], prefix=settings.prefix, days=args.retention_days)
    if args.window_days < 1:
        parser.error("--window-days must be positive")
    settings.require_credentials()
    client = boto3.client(
        "s3",
        endpoint_url=settings.endpoint_url,
        aws_access_key_id=settings.access_key_id,
        aws_secret_access_key=settings.secret_access_key,
        region_name=settings.region,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=30,
            retries={"max_attempts": 2},
        ),
    )
    try:
        current: dict[str, Any] = dict(
            client.get_bucket_lifecycle_configuration(Bucket=settings.bucket)
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchLifecycleConfiguration":
            raise
        current = {"Rules": []}
    plan = retention_configuration(
        current.get("Rules", []), prefix=settings.prefix, days=args.retention_days
    )
    pages = client.get_paginator("list_objects_v2").paginate(
        Bucket=settings.bucket, Prefix=settings.prefix.strip("/") + "/"
    )
    metrics = bundle_metrics(
        (item for page in pages for item in page.get("Contents", [])),
        prefix=settings.prefix,
        now=datetime.now(timezone.utc),
        window_days=args.window_days,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, value in (
        ("lifecycle-before.json", {"Rules": current.get("Rules", [])}),
        ("lifecycle-plan.json", plan),
        ("metrics.json", metrics),
    ):
        (args.output_dir / name).write_text(
            json.dumps(value, indent=2) + "\n", encoding="utf-8"
        )
    (args.output_dir / "index.html").write_text(render_report(metrics), encoding="utf-8")
    if args.apply_retention:
        client.put_bucket_lifecycle_configuration(
            Bucket=settings.bucket,
            LifecycleConfiguration=cast("BucketLifecycleConfigurationTypeDef", plan),
        )
        verified = client.get_bucket_lifecycle_configuration(Bucket=settings.bucket)
        if verified.get("Rules") != plan["Rules"]:
            raise RuntimeError("The stored retention policy differs from the plan")
    print(
        json.dumps(
            {
                "bucket": settings.bucket,
                "prefix": settings.prefix,
                "retention_applied": args.apply_retention,
                "report": str(args.output_dir / "index.html"),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
