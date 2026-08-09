"""Tests for the physical EM500-CO2 ToolBox calibration evidence."""

from __future__ import annotations

import json
from pathlib import Path

from dashboard.chirpstack.milesight_reliability_features import TARGETS


REPORT_PATH = Path("dashboard/chirpstack/reconciliation/em500-co2-toolbox-calibration.json")


def test_physical_calibration_evidence_covers_the_exact_co2_fleet() -> None:
    """Require one identified ToolBox read for every managed EM500-CO2 device."""

    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    expected = {
        (target.name, target.dev_eui) for target in TARGETS if target.family == "em500-co2"
    }
    observed = {(item["name"], item["dev_eui"]) for item in report["devices"]}

    assert observed == expected
    assert len(report["devices"]) == 8
    assert report["source"]["tool"] == "Milesight ToolBox"
    assert report["source"]["transport"] == "NFC"
    assert report["source"]["calibration_screenshots_reviewed"] == 8
    assert report["checks"]["all_eight_co2_devices_identified"] is True
    assert report["checks"]["all_eight_device_reads_used_nfc"] is True


def test_physical_read_records_exact_configuration_without_claiming_history() -> None:
    """Preserve the observed switches without inferring past calibration actions."""

    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))

    assert report["calibration_configuration"] == {
        "auto_background_calibration_enabled": False,
        "barometric_pressure_compensation_enabled": True,
        "co2_measurement_enabled": True,
        "manual_calibration_control": "action-button-present-state-history-not-reported",
        "numerical_calibration_channels": {
            "barometric_pressure_enabled": False,
            "humidity_enabled": False,
            "temperature_enabled": False,
        },
        "numerical_calibration_enabled": False,
        "restore_factory_calibration_control": (
            "action-button-present-state-history-not-reported"
        ),
    }
    assert report["checks"]["all_eight_show_same_configuration"] is True
    assert report["checks"]["calibration_history_not_inferred"] is True
    assert report["checks"]["low_measurements_not_used_to_infer_configuration"] is True
    assert report["writes"] == {
        "ota_calibration_approved": False,
        "ota_calibration_applied": False,
        "physical_calibration_action_applied": False,
    }


def test_screenshot_evidence_is_unique_hashed_and_credential_free() -> None:
    """Keep durable provenance without copying screenshots or retaining secrets."""

    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    screenshots = [
        evidence
        for device in report["devices"]
        for evidence in (
            device["identity_screenshot"],
            device["calibration_screenshot"],
        )
    ]

    assert len({item["file"] for item in screenshots}) == 16
    assert len({item["sha256"] for item in screenshots}) == 16
    assert all(len(item["sha256"]) == 64 for item in screenshots)
    assert all(item["file"].startswith("IMG_") for item in screenshots)

    def all_keys(value: object) -> set[str]:
        if isinstance(value, dict):
            return set(value) | {key for item in value.values() for key in all_keys(item)}
        if isinstance(value, list):
            return {key for item in value for key in all_keys(item)}
        return set()

    assert all_keys(report).isdisjoint(
        {"app_key", "application_key", "nwk_key", "network_key", "password", "token"}
    )
