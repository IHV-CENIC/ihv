"""Audit independent EM500-CO2 DR2 extension windows.

This owner validates the correlated unit-6/unit-8 runtime proof, builds per-device matched
ThingsBoard windows, and concludes the extension audit. CLI dispatch remains separate.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

from dashboard.chirpstack.em500_rf_window_analysis import (
    MINIMUM_EVALUATION_HOURS,
    collect_rf_window,
)
from dashboard.thingsboard.thingsboard_device_queries import (
    device_id,
    device_name,
    load_device_snapshot,
)


EXTENSION_TARGET_NAMES = ("EM500-CO2-915M-6", "EM500-CO2-915M-8")


def extension_pilot_starts(path: Path) -> dict[str, datetime]:
    """Load confirmed per-device DR2 boundaries from the runtime proof.

    Args:
        path: Correlated ChirpStack and ThingsBoard extension runtime report.

    Returns:
        Confirmed UTC pilot boundary keyed by extension device name.

    Raises:
        OSError: If the runtime proof cannot be read.
        ValueError: If the proof is malformed, incomplete, or missing a target.
    """

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("DR2 extension runtime proof is not an object")
    if payload.get("result") != "both-dr2-uplinks-confirmed":
        raise ValueError("DR2 extension runtime proof is not complete")
    devices = payload.get("devices")
    if not isinstance(devices, list):
        raise ValueError("DR2 extension runtime proof has no device list")
    starts: dict[str, datetime] = {}
    for item in devices:
        if not isinstance(item, dict) or item.get("confirmed") is not True:
            continue
        device = item.get("device")
        window = item.get("evaluation_window")
        name = device.get("name") if isinstance(device, dict) else None
        start = window.get("start") if isinstance(window, dict) else None
        if name in EXTENSION_TARGET_NAMES and isinstance(start, str):
            starts[name] = datetime.fromisoformat(start.replace("Z", "+00:00"))
    if set(starts) != set(EXTENSION_TARGET_NAMES):
        raise ValueError("DR2 extension runtime proof is missing a confirmed target")
    return starts


def audit_extension_rf(
    *,
    thingsboard_config: Path,
    runtime_proof: Path,
    recorded_at: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate independent matched RF windows for units 6 and 8.

    Args:
        thingsboard_config: Authenticated ThingsBoard session configuration.
        runtime_proof: Confirmed per-device DR2 boundary report.
        recorded_at: Optional deterministic UTC evaluation time.

    Returns:
        Credential-free per-device windows and extension conclusion.

    Raises:
        OSError: If the runtime proof or ThingsBoard configuration cannot be read.
        ValueError: If evidence, device inventory, windows, or telemetry is invalid.
    """

    end = (recorded_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    starts = extension_pilot_starts(runtime_proof)
    snapshot = load_device_snapshot(thingsboard_config, page_size=100)
    infos = {device_name(item): item for item in snapshot.device_infos}
    devices: list[dict[str, Any]] = []
    for name in EXTENSION_TARGET_NAMES:
        start = starts[name]
        elapsed = end - start
        if elapsed.total_seconds() <= 0:
            raise ValueError(f"The DR2 extension has not started for {name}")
        duration = min(elapsed, timedelta(hours=MINIMUM_EVALUATION_HOURS))
        current_id = device_id(infos.get(name, {}))
        if current_id is None:
            raise ValueError(f"ThingsBoard device is missing: {name}")
        pre = collect_rf_window(
            session=snapshot.session,
            current_device_id=current_id,
            start=start - duration,
            end=start - timedelta(milliseconds=1),
        )
        post = collect_rf_window(
            session=snapshot.session,
            current_device_id=current_id,
            start=start,
            end=start + duration,
        )
        pre_rate = pre["loss_rate"]
        post_rate = post["loss_rate"]
        improved = pre_rate is not None and post_rate is not None and post_rate < pre_rate
        complete = elapsed >= timedelta(hours=MINIMUM_EVALUATION_HOURS)
        devices.append(
            {
                "name": name,
                "pilot_started_at": start.isoformat().replace("+00:00", "Z"),
                "elapsed_hours": elapsed.total_seconds() / 3_600,
                "minimum_window_complete": complete,
                "matched_window_hours": duration.total_seconds() / 3_600,
                "loss_rate_improved": improved,
                "conclusion": ("improved" if improved else "not-improved")
                if complete
                else "provisional",
                "pre_matched": pre,
                "post_matched": post,
                "post_available": collect_rf_window(
                    session=snapshot.session,
                    current_device_id=current_id,
                    start=start,
                    end=end,
                ),
            }
        )
    complete = all(item["minimum_window_complete"] for item in devices)
    improved_count = sum(item["loss_rate_improved"] for item in devices)
    conclusion = "provisional"
    if complete:
        conclusion = (
            "all-improved"
            if improved_count == len(devices)
            else "mixed"
            if improved_count
            else "not-improved"
        )
    return {
        "schema_version": 1,
        "operation": "em500-co2-dr2-extension-rf-audit",
        "recorded_at": end.isoformat().replace("+00:00", "Z"),
        "minimum_evaluation_hours": MINIMUM_EVALUATION_HOURS,
        "minimum_windows_complete": complete,
        "conclusion": conclusion,
        "devices": devices,
    }


__all__ = ["audit_extension_rf", "extension_pilot_starts"]
