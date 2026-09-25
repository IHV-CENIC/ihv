"""Hold multispectral ODM products with gross camera-to-GPS disagreement.

This is a publication screen, not an absolute accuracy certificate. The ODM report is read
from the verified workspace upload before a COG Job or catalog write can proceed.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError

from common.json_helpers import write_json_object_atomically
from ingestion.media_storage_paths import published_set_prefix
from ingestion.review_action_s3_transport import (
    is_missing_object_error,
    review_action_s3_client,
)

_BUCKET = "ihv-cenic"
_MAX_REPORT_BYTES = 1024 * 1024
_MAX_AVERAGE_GPS_ERROR_M = 5.0
_MAX_GPS_CE90_M = 10.0


def review_odm_geometry(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Read one uploaded ODM report and classify gross multispectral geometry.

    A missing or malformed report fails the gate. A transport error leaves publication waiting
    so a later controller tick can retry without rerunning ODM.
    """

    prefix = published_set_prefix(str(entry["set_prefix"]).strip("/"))
    key = f"{prefix}/derivatives/odm/odm_report/stats.json"
    source_uri = f"s3://{_BUCKET}/{key}"
    result: dict[str, Any] = {
        "source_uri": source_uri,
        "policy": {
            "max_average_gps_error_m": _MAX_AVERAGE_GPS_ERROR_M,
            "max_gps_ce90_m": _MAX_GPS_CE90_M,
        },
    }
    try:
        body = review_action_s3_client(None).get_object(Bucket=_BUCKET, Key=key)["Body"]
        try:
            raw = body.read(_MAX_REPORT_BYTES + 1)
        finally:
            body.close()
    except ClientError as exc:
        if is_missing_object_error(exc):
            return {**result, "status": "failed", "reason": "odm_geometry_stats_missing"}
        return {**result, "status": "unavailable", "reason": "odm_geometry_stats_read_error"}
    except (BotoCoreError, OSError, TimeoutError):
        return {**result, "status": "unavailable", "reason": "odm_geometry_stats_read_error"}
    result["sha256"] = hashlib.sha256(raw).hexdigest()
    if len(raw) > _MAX_REPORT_BYTES:
        return {**result, "status": "failed", "reason": "odm_geometry_stats_too_large"}
    try:
        stats = json.loads(raw)
        gps = stats["gps_errors"]
        reconstruction = stats["reconstruction_statistics"]
        average_value = gps["average_error"]
        ce90_value = gps["ce90"]
        shots = reconstruction["reconstructed_shots_count"]
        if (
            type(average_value) not in (int, float)
            or type(ce90_value) not in (int, float)
            or type(shots) is not int
            or reconstruction["has_gps"] is not True
        ):
            raise ValueError("invalid ODM GPS statistics")
        average = float(average_value)
        ce90 = float(ce90_value)
        if (
            shots <= 0
            or not math.isfinite(average)
            or not math.isfinite(ce90)
            or average < 0
            or ce90 < 0
        ):
            raise ValueError("invalid ODM GPS statistics")
    except (ValueError, TypeError, KeyError, OverflowError, json.JSONDecodeError):
        return {**result, "status": "failed", "reason": "odm_geometry_stats_invalid"}
    result["metrics"] = {
        "average_gps_error_m": average,
        "gps_ce90_m": ce90,
        "reconstructed_shots": shots,
    }
    if average > _MAX_AVERAGE_GPS_ERROR_M or ce90 > _MAX_GPS_CE90_M:
        return {**result, "status": "failed", "reason": "odm_gps_error_exceeds_limit"}
    return {**result, "status": "passed"}


def gate_odm_geometry(
    entry: Mapping[str, Any],
    execution: dict[str, Any],
    report_directory: Path,
) -> bool:
    """Persist the review and block publication unless its GPS screen passes."""

    if entry.get("asset_class") != "drone_multispectral":
        return True
    review = review_odm_geometry(entry)
    path = (
        report_directory / "direct-odm-batch" / f"{entry['dataset_id']}-geometry-review.json"
    )
    write_json_object_atomically(path, review)
    execution.setdefault("report_paths", {})["geometry_review"] = str(path)
    if review["status"] == "passed":
        execution.pop("reason", None)
        return True
    execution["reason"] = str(review["reason"])
    if review["status"] == "failed":
        execution["state"] = "failed"
    return False


__all__ = ["gate_odm_geometry", "review_odm_geometry"]
