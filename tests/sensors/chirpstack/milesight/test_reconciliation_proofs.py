"""Credential-free contract checks for persisted ChirpStack reconciliation proofs."""

from __future__ import annotations

import json
from pathlib import Path

from sensors.chirpstack.milesight.dr2_pilot.dr2_pilot_planning import (
    PILOT_ADR_ALGORITHM_ID,
    PILOT_TARGET,
)
from sensors.chirpstack.milesight.reliability_policy import (
    FEATURE_COMMANDS,
    FEATURE_RESPONSES,
)
from sensors.chirpstack.history_recovery import (
    milesight_time_point_query,
    milesight_time_range_query,
)


def test_live_history_proof_correlates_query_delivery_and_no_data_response() -> None:
    """Protect the credential-free live proof against contradictory evidence drift."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/em500-co2-1-history-proof.json"
        ).read_text(encoding="utf-8")
    )
    original = proof["original_unconfirmed_query"]
    repeated = proof["repeat_confirmed_query"]

    assert (
        original["payload"]
        == milesight_time_point_query(original["query_timestamp"]).payload.hex()
    )
    assert original["application_response_observed"] is False
    assert (
        repeated["payload"]
        == milesight_time_point_query(repeated["query_timestamp"]).payload.hex()
    )
    assert (
        repeated["thingsboard_observation"]["timestamp_ms"] // 1000
        == repeated["query_timestamp"]
    )
    assert repeated["device_ack"]["acknowledged"] is True
    assert repeated["device_ack"]["f_cnt_down"] == repeated["gateway_txack"]["f_cnt_down"]
    assert repeated["application_response"]["payload"] == "fc6b02"


def test_live_fleet_proof_bounds_and_correlates_every_no_data_range() -> None:
    """Protect all nine point-plus-range results against evidence drift."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/milesight-fleet-history-proof.json"
        ).read_text(encoding="utf-8")
    )

    assert len(proof["point_queries"]) == 9
    assert len(proof["range_queries"]) == 9
    assert {item["name"] for item in proof["point_queries"]} == {
        item["name"] for item in proof["range_queries"]
    }
    for item in proof["point_queries"]:
        assert (
            item["query_payload"]
            == milesight_time_point_query(item["query_timestamp"]).payload.hex()
        )
        assert item["device_ack"]["acknowledged"] is True
        assert (
            item["application_response"].get("data")
            or item["application_response"].get("payload")
        ) == "fc6b02"
    for item in proof["range_queries"]:
        assert item["query_end"] - item["query_start"] == 20 * 60
        assert item["maximum_possible_records"] == 3
        assert (
            item["query_payload"]
            == milesight_time_range_query(item["query_start"], item["query_end"]).payload.hex()
        )
        assert item["device_ack"]["acknowledged"] is True
        assert item["device_ack"]["queue_item_id"] == item["queue_item_id"]
        assert item["gateway_txack"]["queue_item_id"] == item["queue_item_id"]
        assert item["device_ack"]["f_cnt_down"] == item["gateway_txack"]["f_cnt_down"]
        assert item["application_response"]["data"] == "fc6c02"
        assert item["queue_items_after_capture"] == 0


def test_live_reliability_rollout_proves_every_device_setting_response() -> None:
    """Protect the nine-device setting and isolated pilot evidence against drift."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/milesight-reliability-rollout.json"
        ).read_text(encoding="utf-8")
    )

    assert proof["fleet"] == {"active_milesight_targets": 9}
    assert set(proof["features"]) == set(FEATURE_COMMANDS)
    for feature, detail in proof["features"].items():
        assert detail["command"] == FEATURE_COMMANDS[feature].hex()
        assert detail["expected_device_response"] == FEATURE_RESPONSES[feature].hex()
        assert detail["verified_targets"] == 9
        assert len(detail["results"]) == 9
        for item in detail["results"]:
            assert item["verified"] is True
            assert item["device_ack"]["acknowledged"] is True
            assert item["device_ack"]["queue_item_id"] == item["queue_item_id"]
            assert item["gateway_txack"]["queue_item_id"] == item["queue_item_id"]
            assert item["device_response"]["data"] == detail["expected_device_response"]
            assert item["queue_items_after_capture"] == 0
    pilot = proof["unit_5_dr2_pilot"]
    assert pilot["device"] == {
        "dev_eui": PILOT_TARGET.dev_eui,
        "name": PILOT_TARGET.name,
    }
    assert pilot["dr_ceiling"] == {"source": "adr_algorithm", "max_dr": 2}
    assert pilot["inherited_supported_uplink_data_rates"] == []
    assert all(count == 0 for count in pilot["peer_queues_after"].values())


def test_live_sensor_delivery_audit_separates_active_fleet_from_exceptions() -> None:
    """Keep current sink claims bounded to devices that are actually active."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/sensor-delivery-audit.json"
        ).read_text(encoding="utf-8")
    )

    assert {
        key: proof["fleet"][key]
        for key in (
            "configured_devices",
            "active_devices",
            "inactive_devices",
            "active_chirpstack_current",
            "active_thingsboard_current",
        )
    } == {
        "configured_devices": 27,
        "active_devices": 25,
        "inactive_devices": 2,
        "active_chirpstack_current": 25,
        "active_thingsboard_current": 25,
    }
    assert proof["fleet"]["maximum_chirpstack_to_thingsboard_lag_milliseconds"] <= 1000
    assert proof["sinks"]["chirpstack"]["receiving_all_active"] is True
    assert proof["sinks"]["thingsboard"]["receiving_all_active"] is True
    assert proof["sinks"]["influxdb"] == {
        "receiving_all_active": False,
        "verification": "failed",
        "integration_version": "INFLUXDB_2",
        "application_count": 11,
        "distinct_contracts": 1,
        "integration_token_probe_http_status": 401,
        "operator_query_error": "HTTP 401",
        "latest_per_device": "unavailable-because-authorization-failed",
    }
    assert {(item["name"], item["reason"]) for item in proof["inactive_exceptions"]} == {
        ("EM300-DI", "stale-not-current"),
        ("Seismic Sensor", "never-joined"),
    }


def test_chirpstack_upgrade_proof_has_no_old_account_runtime_dependency() -> None:
    """Retain version, owner, recovery, and health boundaries without credentials."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/chirpstack-upgrade.json"
        ).read_text(encoding="utf-8")
    )

    assert proof["upgrade"]["from_version"] == "4.13.0"
    assert proof["upgrade"]["to_version"] == "4.19.0"
    assert proof["runtime_owner"]["user"] == "ihv"
    assert proof["runtime_owner"]["admin"] is True
    assert proof["runtime_owner"]["legacy_user_docker_desktop_autostart_disabled"] is True
    assert "johngraham" not in json.dumps(proof["runtime_owner"])
    assert proof["backup"]["owner"] == "ihv:staff"
    assert proof["backup"]["source_copy_byte_verified"] is True
    assert proof["post_upgrade"]["containers_running"] == 7
    assert proof["post_upgrade"]["tenant_api"] == "healthy"
    assert proof["post_upgrade"]["custom_adr_algorithm"]["id"] == (PILOT_ADR_ALGORITHM_ID)
    assert proof["post_upgrade"]["custom_adr_algorithm"]["registered"] is True
    assert proof["host"]["automatic_login_user"] == "ihv"
    assert proof["host"]["automatic_login_reboot_verified"] is False


def test_payload_mismatch_classification_proof_is_complete_and_credential_free() -> None:
    """Protect the classified repair directions and hashed-only samples."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/"
            "sensor-store-payload-mismatch-classification.json"
        ).read_text(encoding="utf-8")
    )

    assert proof["device_count"] == 11
    assert proof["mismatch_count"] == 31
    assert proof["classification_counts"] == {
        "matched_frame_value_conflict": 3,
        "postgres_non_scalar_not_timeseries_repairable": 2,
        "resolved_since_source_report": 11,
        "thingsboard_only_value_on_matched_frame": 15,
    }
    assert proof["thingsboard_repair_candidate_frame_count"] == 0
    assert proof["postgres_repair_candidate_frame_count"] == 120_225
    assert proof["conflicting_value_frame_count"] == 67
    assert proof["all_mismatches_classified"] is True
    assert proof["credentials_in_report"] is False

    mismatches = [mismatch for device in proof["devices"] for mismatch in device["mismatches"]]
    assert len(mismatches) == 31
    assert sum(item["postgres_only_scalar_frame_count"] for item in mismatches) == 0
    assert {
        decision: sum(item["repair_decision"] == decision for item in mismatches)
        for decision in {
            "manual_value_review_required",
            "no_scalar_timeseries_repair",
            "no_write_needed",
            "review_missing_postgres_scalar_repair",
        }
    } == {
        "manual_value_review_required": 3,
        "no_scalar_timeseries_repair": 2,
        "no_write_needed": 11,
        "review_missing_postgres_scalar_repair": 15,
    }
    assert all("samples" not in item for item in mismatches)
    assert "thingsboard_values" not in json.dumps(proof)
    assert "influx_postgres_values" not in json.dumps(proof)


def test_uv_a_postgres_repair_plan_is_exact_and_credential_free() -> None:
    """Protect the reviewed single-field repair scope and exact approval contract."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/sensor-store-uv-a-postgres-repair-plan.json"
        ).read_text(encoding="utf-8")
    )

    assert proof["apply"] is False
    assert proof["selected_devices"] == ["SDI-12-LS-US915-6"]
    assert proof["selected_payload_keys"] == ["data_uv_a_irradiance_w_m2"]
    assert proof["planned_value_count"] == 120_211
    assert proof["conflicting_value_count"] == 0
    assert proof["eligible_for_apply"] is True
    assert proof["credentials_in_report"] is False
    assert proof["raw_values_in_report"] is False
    assert len(proof["plan_sha256"]) == 64
    assert len(proof["parity_report_sha256"]) == 64


def test_uv_a_postgres_repair_apply_converged_without_conflicts() -> None:
    """Protect the exact approved write count and immediate post-write parity proof."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/sensor-store-uv-a-postgres-repair-apply.json"
        ).read_text(encoding="utf-8")
    )

    assert proof["apply"] is True
    assert proof["written_value_count"] == 120_211
    assert proof["remaining_candidate_value_count"] == 0
    assert proof["post_write_conflicting_value_count"] == 0
    assert proof["post_write_verified"] is True
    assert proof["post_write_devices"] == [
        {
            "conflict_frame_samples": [],
            "conflicting_value_count": 0,
            "dev_eui": "a8404117585fd05d",
            "device_name": "SDI-12-LS-US915-6",
            "equal_value_count": 151_373,
            "key": "data_uv_a_irradiance_w_m2",
            "matched_frame_count": 302_037,
            "planned_value_count": 0,
            "postgres_value_count": 151_373,
            "thingsboard_value_count": 151_373,
        }
    ]
    assert proof["credentials_in_report"] is False
    assert proof["raw_values_in_report"] is False


def test_uv_a_postgres_repair_independent_verification_is_resolved() -> None:
    """Keep the independent classifier proof separate from the apply report."""

    proof = json.loads(
        Path(
            "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/"
            "sensor-store-uv-a-postgres-repair-verification.json"
        ).read_text(encoding="utf-8")
    )
    mismatches = {item["key"]: item for item in proof["devices"][0]["mismatches"]}

    uv_a = mismatches["data_uv_a_irradiance_w_m2"]
    assert uv_a == {
        "classification": "resolved_since_source_report",
        "conflicting_value_frame_count": 0,
        "equal_value_frame_count": 151_373,
        "key": "data_uv_a_irradiance_w_m2",
        "postgres_value_count": 151_373,
        "repair_decision": "no_write_needed",
        "thingsboard_value_count": 151_373,
    }
    assert proof["postgres_repair_candidate_frame_count"] == 0
    assert proof["thingsboard_repair_candidate_frame_count"] == 0
    assert proof["credentials_in_report"] is False
