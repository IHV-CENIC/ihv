"""Contracts for Prometheus-to-SMTP alert delivery."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from scripts.k8s_failure_alert_state import resource_key
from scripts import prometheus_alert_contract
from scripts import prometheus_alert_email_bridge as bridge


ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / "dashboard" / "monitoring" / "prometheus-email-bridge.yaml"
RECONCILER = ROOT / "dashboard" / "monitoring" / "reconcile_thingsboard_influxdb_alerts.sh"
VALIDATOR = ROOT / "dashboard" / "monitoring" / "validate_prometheus_email_delivery.sh"
MAKEFILE = ROOT / "Makefile"
ASSET_OWNER = ROOT / "scripts" / "failure_logging_asset_paths.sh"


def _documents() -> list[dict[str, object]]:
    return [document for document in yaml.safe_load_all(MANIFEST.read_text()) if document]


def _alert(
    name: str,
    *,
    state: str = "firing",
    namespace: str = "nrp-thingsboard",
    team: str = "ihv",
    pod: str = "influxdb-standby-0",
) -> dict[str, object]:
    return {
        "labels": {
            "alertname": name,
            "namespace": namespace,
            "team": team,
            "severity": "warning",
            "pod": pod,
        },
        "annotations": {"summary": "summary", "description": "description"},
        "state": state,
        "activeAt": "2026-08-21T02:00:00Z",
        "value": "1",
    }


def test_bridge_selects_only_firing_owned_ihv_alert_series() -> None:
    alerts = [
        _alert("IHVWorkloadMemoryWarning"),
        _alert("IHVWorkloadMemoryCritical", state="pending"),
        _alert("OtherTeamAlert"),
        _alert("IHVWrongNamespace", namespace="other"),
        _alert("IHVWrongTeam", team="other"),
    ]

    selected = prometheus_alert_contract.firing_alerts(
        alerts,
        namespace="nrp-thingsboard",
        team="ihv",
    )

    assert list(selected) == ["IHVWorkloadMemoryWarning[pod=influxdb-standby-0]"]
    assert (
        prometheus_alert_contract.alert_reason(next(iter(selected.values())))
        == "summary: description"
    )
    assert prometheus_alert_contract.__all__ == [
        "ALERT_RESOURCE_TYPE",
        "alert_reason",
        "alert_resource_name",
        "firing_alerts",
        "previous_firing_alerts",
    ]
    for moved_name in (
        "_alert_reason",
        "_alert_resource_name",
        "_firing_alerts",
        "_previous_firing_alerts",
        "_string_mapping",
    ):
        assert not hasattr(bridge, moved_name)


def test_bridge_sends_new_failure_and_resolved_recovery_through_shared_sender(
    monkeypatch,
) -> None:
    old_name = "IHVInfluxDBQueryErrorsWarning[service=primary]"
    state = {
        "version": 1,
        "resources": {
            resource_key(
                "nrp-thingsboard",
                prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                old_name,
            ): {
                "namespace": "nrp-thingsboard",
                "resource_type": prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                "resource_name": old_name,
                "status": "failing",
            },
            resource_key(
                "nrp-thingsboard",
                bridge.BRIDGE_RESOURCE_TYPE,
                bridge.BRIDGE_RESOURCE_NAME,
            ): {
                "namespace": "nrp-thingsboard",
                "resource_type": bridge.BRIDGE_RESOURCE_TYPE,
                "resource_name": bridge.BRIDGE_RESOURCE_NAME,
                "status": "failing",
            },
        },
    }
    calls: list[dict[str, str]] = []

    class FakeStore:
        def load(self) -> dict[str, object]:
            return json.loads(json.dumps(state))

    monkeypatch.setattr(bridge, "_state_store", lambda: FakeStore())
    monkeypatch.setattr(
        bridge,
        "_fetch_alerts",
        lambda: [_alert("IHVWorkloadMemoryCritical", pod="thingsboard-native-core-abc")],
    )
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert bridge.run_bridge() == 0
    assert [(call["resource_type"], call["status"]) for call in calls] == [
        (bridge.BRIDGE_RESOURCE_TYPE, "ok"),
        (prometheus_alert_contract.ALERT_RESOURCE_TYPE, "failing"),
        (prometheus_alert_contract.ALERT_RESOURCE_TYPE, "ok"),
    ]
    assert calls[1]["resource_name"] == (
        "IHVWorkloadMemoryCritical[pod=thingsboard-native-core-abc]"
    )
    assert calls[2]["resource_name"] == old_name
    assert calls[1]["details_file"]


def test_bridge_records_api_outage_without_failing_each_scheduled_job(
    monkeypatch,
) -> None:
    calls: list[dict[str, str]] = []

    class FakeStore:
        def load(self) -> dict[str, object]:
            return {"version": 1, "resources": {}}

    monkeypatch.setattr(bridge, "_state_store", lambda: FakeStore())
    monkeypatch.setattr(
        bridge,
        "_fetch_alerts",
        lambda: (_ for _ in ()).throw(OSError("temporary network failure")),
    )
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert bridge.run_bridge() == 0
    assert len(calls) == 1
    assert calls[0]["resource_type"] == bridge.BRIDGE_RESOURCE_TYPE
    assert calls[0]["status"] == "failing"
    assert "API could not be read" in calls[0]["reason"]


def test_bridge_propagates_api_outage_transition_failure(monkeypatch) -> None:
    class FakeStore:
        def load(self) -> dict[str, object]:
            return {"version": 1, "resources": {}}

    monkeypatch.setattr(bridge, "_state_store", lambda: FakeStore())
    monkeypatch.setattr(
        bridge,
        "_fetch_alerts",
        lambda: (_ for _ in ()).throw(OSError("temporary network failure")),
    )
    monkeypatch.setattr(bridge, "_send_transition", lambda **values: 1)

    assert bridge.run_bridge() == 1


def test_delivery_validation_uses_shared_sender_for_failure_and_recovery(
    monkeypatch,
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(
        bridge.send_k8s_failure_alert,
        "main",
        lambda argv: calls.append(argv) or 0,
    )

    assert bridge.main(["--validate-delivery"]) == 0
    assert len(calls) == 2
    assert "--status" not in calls[0]
    assert calls[1][calls[1].index("--status") + 1] == "ok"
    assert "intentional-delivery-test" in calls[0]


def test_bridge_manifest_is_minimally_privileged_and_guaranteed() -> None:
    documents = _documents()
    role = next(document for document in documents if document["kind"] == "Role")
    cronjob = next(document for document in documents if document["kind"] == "CronJob")
    rule = role["rules"][0]
    job_spec = cronjob["spec"]["jobTemplate"]["spec"]
    container = job_spec["template"]["spec"]["containers"][0]
    environment = {entry["name"]: entry for entry in container["env"]}

    assert rule == {
        "apiGroups": ["batch"],
        "resources": ["cronjobs"],
        "resourceNames": ["ihv-prometheus-alert-email"],
        "verbs": ["get", "patch"],
    }
    assert cronjob["spec"]["schedule"] == "* * * * *"
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    bounded_network_seconds = sum(
        int(environment[name]["value"])
        for name in ("PROMETHEUS_ALERT_TIMEOUT_SECONDS", "SMTP_TIMEOUT_SECONDS")
    )
    assert job_spec["activeDeadlineSeconds"] >= bounded_network_seconds + 60
    assert container["image"] == (
        "python:3.14.7-slim-trixie@"
        "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4"
    )
    assert container["resources"]["requests"] == container["resources"]["limits"]
    assert container["resources"]["limits"] == {"cpu": "25m", "memory": "64Mi"}
    assert environment["FAILURE_ALERT_STATE_BACKEND"]["value"] == ("kubernetes-annotation")
    assert environment["SEND_RECOVERY_ALERTS"]["value"] == "1"
    assert container["envFrom"] == [{"secretRef": {"name": "ihv-prometheus-email-smtp"}}]


def test_reconciler_stages_shared_alert_harness_and_copies_smtp_secret() -> None:
    source = RECONCILER.read_text(encoding="utf-8")
    validator = VALIDATOR.read_text(encoding="utf-8")
    makefile = MAKEFILE.read_text(encoding="utf-8")
    asset_owner = ASSET_OWNER.read_text(encoding="utf-8")

    assert "failure_alert_asset_paths" in source
    assert "scripts/prometheus_alert_contract.py" in asset_owner
    assert "ihv-prometheus-alert-email-scripts" in source
    assert "jhub-hub-restart-email" in source
    assert "ihv-prometheus-email-smtp" in source
    assert "prometheus-email-bridge.yaml" in source
    assert 'args = ["--validate-delivery"]' in validator
    assert ".metadata.ownerReferences" in validator
    assert "ttlSecondsAfterFinished = 3600" in validator
    assert "thingsboard-influxdb-monitoring-email-test:" in makefile
