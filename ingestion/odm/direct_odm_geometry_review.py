"""Hold ODM products with poor shot retention or gross camera-to-GPS disagreement.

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

from common.io.json_helpers import write_json_object_atomically
from storage.s3.s3_client import is_missing_object_error
from ingestion.storage.media_storage_paths import (
    ODM_STATS_PATH,
    odm_output_key,
    published_set_prefix,
)
from ingestion.storage.s3_clients import DEFAULT_PROFILE, s3_client

_BUCKET = "ihv-cenic"
_MAX_REPORT_BYTES = 1024 * 1024
_MAX_AVERAGE_GPS_ERROR_M = 5.0
_MAX_GPS_CE90_M = 10.0
_MIN_RECONSTRUCTED_SHOT_RATIO = 0.90
_SUPPORTED_ASSET_CLASSES = frozenset({"drone_rgb_image", "drone_multispectral"})


def review_odm_geometry(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Read one ODM report and screen shot retention and GPS geometry.

    A missing or malformed report fails the gate. A transport error leaves publication waiting
    so a later controller tick can retry without rerunning ODM.
    """

    prefix = published_set_prefix(str(entry["set_prefix"]).strip("/"))
    key = odm_output_key(prefix, ODM_STATS_PATH)
    source_uri = f"s3://{_BUCKET}/{key}"
    result: dict[str, Any] = {
        "source_uri": source_uri,
        "policy": {
            "min_reconstructed_shot_ratio": _MIN_RECONSTRUCTED_SHOT_RATIO,
            "max_reconstruction_components": 1,
            "gps_error_screen": entry.get("asset_class") == "drone_multispectral",
            **(
                {
                    "max_average_gps_error_m": _MAX_AVERAGE_GPS_ERROR_M,
                    "max_gps_ce90_m": _MAX_GPS_CE90_M,
                }
                if entry.get("asset_class") == "drone_multispectral"
                else {}
            ),
        },
    }
    try:
        body = s3_client(DEFAULT_PROFILE).get_object(Bucket=_BUCKET, Key=key)["Body"]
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
        reconstruction = stats["reconstruction_statistics"]
        initial = reconstruction["initial_shots_count"]
        shots = reconstruction["reconstructed_shots_count"]
        components = reconstruction["components"]
        if (
            type(initial) is not int
            or type(shots) is not int
            or type(components) is not int
            or initial <= 0
            or shots <= 0
            or shots > initial
            or components <= 0
        ):
            raise ValueError("invalid ODM reconstruction statistics")
        ratio = shots / initial
        result["metrics"] = {
            "initial_shots": initial,
            "reconstructed_shots": shots,
            "reconstructed_shot_ratio": ratio,
            "reconstruction_components": components,
        }
        if entry.get("asset_class") == "drone_multispectral":
            gps = stats["gps_errors"]
            average_value = gps["average_error"]
            ce90_value = gps["ce90"]
            if (
                type(average_value) not in (int, float)
                or type(ce90_value) not in (int, float)
                or reconstruction["has_gps"] is not True
            ):
                raise ValueError("invalid ODM GPS statistics")
            average = float(average_value)
            ce90 = float(ce90_value)
            if (
                not math.isfinite(average)
                or not math.isfinite(ce90)
                or average < 0
                or ce90 < 0
            ):
                raise ValueError("invalid ODM GPS statistics")
            result["metrics"].update({"average_gps_error_m": average, "gps_ce90_m": ce90})
    except (ValueError, TypeError, KeyError, OverflowError, json.JSONDecodeError):
        return {**result, "status": "failed", "reason": "odm_geometry_stats_invalid"}
    if ratio < _MIN_RECONSTRUCTED_SHOT_RATIO or components != 1:
        return {**result, "status": "failed", "reason": "odm_reconstruction_incomplete"}
    if entry.get("asset_class") == "drone_multispectral" and (
        average > _MAX_AVERAGE_GPS_ERROR_M or ce90 > _MAX_GPS_CE90_M
    ):
        return {**result, "status": "failed", "reason": "odm_gps_error_exceeds_limit"}
    return {**result, "status": "passed"}


def gate_odm_geometry(
    entry: Mapping[str, Any],
    execution: dict[str, Any],
    report_directory: Path,
) -> bool:
    """Persist the review and block publication unless its geometry screens pass."""

    if entry.get("asset_class") not in _SUPPORTED_ASSET_CLASSES:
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
