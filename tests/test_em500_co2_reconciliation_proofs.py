"""Credential-free proofs for persisted EM500-CO2 reconciliation artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


RECONCILIATION_DIR = Path("tests/fixtures/operational_evidence/sensors/chirpstack/evidence")


def _load_report(filename: str) -> dict[str, Any]:
    """Load one checked-in reconciliation artifact by filename."""

    return json.loads((RECONCILIATION_DIR / filename).read_text(encoding="utf-8"))


def test_status_report_proves_calibration_is_not_reported() -> None:
    """Protect the eight-device negative readback and empty-queue evidence."""

    report = _load_report("em500-co2-status-readback.json")

    assert report["payload"] == "ff28ff"
    assert report["completed_targets"] == report["target_count"] == 8
    assert all(item["confirmed_acknowledged"] is True for item in report["results"])
    assert all(item["calibration_state_reported"] is False for item in report["results"])
    assert all(item["queue_items_after_capture"] == 0 for item in report["results"])


def test_history_integrity_report_covers_all_em500_co2_devices() -> None:
    """Require complete retained four-measurement bundles on all eight devices."""

    report = _load_report("em500-co2-history-integrity.json")

    assert report["complete_targets"] == report["target_count"] == 8
    assert all(
        item["all_retained_observations_complete"] is True for item in report["devices"]
    )
    assert all(
        set(item["row_counts"].values()) == {item["distinct_observation_timestamps"]}
        for item in report["devices"]
    )


def test_rf_report_proves_the_unit_5_pilot_improved_at_24_hours() -> None:
    """Protect the completed matched result and effective DR2 evidence."""

    report = _load_report("em500-co2-rf-pilot-audit.json")
    unit_5 = next(item for item in report["devices"] if item["name"].endswith("-5"))

    assert report["minimum_window_complete"] is True
    assert report["matched_window_hours"] == 24
    assert report["conclusion"] == "improved"
    assert unit_5["pre_matched"]["missing_uplinks"] == 25
    assert unit_5["post_matched"]["missing_uplinks"] == 13
    assert unit_5["post_matched"]["loss_rate"] < unit_5["pre_matched"]["loss_rate"]
    assert set(unit_5["post_available"]["data_rate_counts"]) == {"2"}


def test_dr2_extension_evidence_is_bounded_and_correlated() -> None:
    """Protect profile reconciliation, exact assignments, and both DR2 boundaries."""

    reconciliation = _load_report("em500-co2-dr2-profile-reconciliation.json")
    assert reconciliation["profile_reconciliation_fields"] == [
        "description",
        "measurements",
    ]
    assert reconciliation["profile_reconciled"] is True
    assert reconciliation["device_updated"] is False
    assert reconciliation["rollback_performed"] is False
    assert all(count == 0 for count in reconciliation["queues_after"].values())

    applied = _load_report("em500-co2-dr2-extension-apply.json")
    assert applied["updated_devices"] == [
        "EM500-CO2-915M-6",
        "EM500-CO2-915M-8",
    ]
    assert applied["profile_reconciliation_required"] is False
    assert applied["rollback_performed"] is False
    assert all(count == 0 for count in applied["queues_after"].values())

    runtime = _load_report("em500-co2-dr2-extension-runtime.json")
    assert runtime["result"] == "both-dr2-uplinks-confirmed"
    assert all(count == 0 for count in runtime["queues"].values())
    assert {item["device"]["name"] for item in runtime["devices"]} == {
        "EM500-CO2-915M-6",
        "EM500-CO2-915M-8",
    }
    for item in runtime["devices"]:
        assert item["confirmed"] is True
        assert all(item["checks"].values())
        assert item["dr2_uplink"]["dr"] == 2
        assert item["dr2_uplink"]["f_cnt"] == 4038
        assert item["evaluation_window"]["start"] == item["dr2_uplink"]["thingsboard_time"]

    rf = _load_report("em500-co2-dr2-extension-rf-audit.json")
    assert rf["minimum_windows_complete"] is True
    assert rf["conclusion"] == "all-improved"
    assert all(item["loss_rate_improved"] is True for item in rf["devices"])
    assert all(
        item["post_matched"]["loss_rate"] < item["pre_matched"]["loss_rate"]
        for item in rf["devices"]
    )
    assert all(
        set(item["post_available"]["data_rate_counts"]) == {"2"} for item in rf["devices"]
    )


def test_lorawan_rf_audit_preserves_the_fleet_boundary() -> None:
    """Protect the complete RF inventory, gateway evidence, and power-observability limit."""

    report = _load_report("lorawan-fleet-rf-audit.json")

    assert len(report["devices"]) == 27
    assert sum(report["classification_counts"].values()) == 27
    assert report["gateway"]["configured_gateway_count"] == 1
    gateway = report["gateway"]["gateways"][0]
    assert gateway["state"] == "ONLINE"
    assert len(gateway["received_packets_by_frequency"]) == 8
    assert all(item["adr_algorithm_id"] for item in report["devices"])
    assert report["power_assessment"]["actual_device_tx_power_observable"] is False
    assert report["interference_assessment"]["broad_interference_observed"] is False


def test_local_history_report_matches_all_eight_devices() -> None:
    """Require exact-value device-history proof and empty final queues."""

    report = _load_report("em500-co2-local-history-verification.json")

    assert report["verified_targets"] == report["target_count"] == 8
    assert all(item["verified"] is True for item in report["results"])
    assert all(item["probe"]["confirmed_acknowledged"] is True for item in report["results"])
    assert all(item["probe"]["queue_items_after_capture"] == 0 for item in report["results"])
    assert all(item["matches"][0]["values_match"] is True for item in report["results"])
    assert all(
        item["matches"][0]["timestamp_difference_ms"] <= 60_000 for item in report["results"]
    )
