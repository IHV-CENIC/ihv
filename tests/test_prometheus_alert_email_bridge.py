"""Contracts for Prometheus-to-SMTP alert delivery."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import yaml

from scripts.k8s_failure_alert_state import resource_key
from scripts import prometheus_alert_contract
from scripts import prometheus_alert_email_bridge as bridge
from scripts import prometheus_alert_query


ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / "dashboard" / "monitoring" / "prometheus-email-bridge.yaml"
RECONCILER = ROOT / "dashboard" / "monitoring" / "reconcile_thingsboard_influxdb_alerts.sh"
VALIDATOR = ROOT / "dashboard" / "monitoring" / "validate_prometheus_email_delivery.sh"
MAKEFILE = ROOT / "Makefile"
ASSET_OWNER = ROOT / "scripts" / "failure_logging_asset_paths.sh"
AUDIT_QUERY = ROOT / "dashboard" / "monitoring" / "query_alert_delivery_audit.sh"


class _FakeStore:
    def __init__(self, state: dict[str, object] | None = None) -> None:
        self.state = json.loads(json.dumps(state or {"version": 1, "resources": {}}))
        self.writes: list[dict[str, object]] = []

    def load(self) -> dict[str, object]:
        return json.loads(json.dumps(self.state))

    def write(self, state: dict[str, object]) -> None:
        self.state = json.loads(json.dumps(state))
        self.writes.append(json.loads(json.dumps(state)))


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


def test_bridge_namespace_list_preserves_blank_default_and_stable_deduplication(
    monkeypatch,
) -> None:
    """Keep the bridge's historical blank default while sharing list normalization."""

    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", "   ")
    assert bridge._namespaces() == bridge.DEFAULT_NAMESPACES

    monkeypatch.setenv(
        "PROMETHEUS_ALERT_NAMESPACES",
        " ihv-cenic, nrp-thingsboard,ihv-cenic ",
    )
    assert bridge._namespaces() == ("ihv-cenic", "nrp-thingsboard")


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
        namespaces=("nrp-thingsboard",),
        team="ihv",
    )

    assert list(selected) == [
        ("nrp-thingsboard", "IHVWorkloadMemoryWarning[pod=influxdb-standby-0]")
    ]
    assert (
        prometheus_alert_contract.alert_reason(next(iter(selected.values())))
        == "summary: description"
    )
    assert prometheus_alert_contract.__all__ == [
        "ALERT_RESOURCE_TYPE",
        "alert_reason",
        "alert_resource_name",
        "alert_series_key",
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


def test_scoped_query_fetches_only_firing_series_and_preserves_rule_annotations(
    monkeypatch,
) -> None:
    calls: list[tuple[str, list[tuple[str, str]], float]] = []

    def fake_request(
        url: str,
        parameters: list[tuple[str, str]],
        *,
        timeout_seconds: float,
    ) -> dict[str, object]:
        calls.append((url, parameters, timeout_seconds))
        if url.endswith("/query"):
            return {
                "status": "success",
                "data": {
                    "resultType": "vector",
                    "result": [
                        {
                            "metric": {
                                "__name__": "ALERTS",
                                "alertname": "IHVWorkloadMemoryWarning",
                                "alertstate": "firing",
                                "namespace": "nrp-thingsboard",
                                "team": "ihv",
                                "severity": "warning",
                                "pod": "influxdb-standby-0",
                            },
                            "value": [1_777_000_000, "1"],
                        }
                    ],
                },
            }
        return {
            "status": "success",
            "data": {
                "groups": [
                    {
                        "rules": [
                            {
                                "alerts": [_alert("IHVWorkloadMemoryWarning")],
                            }
                        ]
                    }
                ]
            },
        }

    monkeypatch.setattr(prometheus_alert_query, "_request_json", fake_request)

    alerts = prometheus_alert_query.fetch_firing_alerts(
        namespaces=("nrp-thingsboard",),
        team="ihv",
    )

    assert alerts == [_alert("IHVWorkloadMemoryWarning")]
    query_parameters = dict(calls[0][1])
    assert query_parameters["query"] == (
        'ALERTS{alertstate="firing",namespace="nrp-thingsboard",team="ihv",'
        'alertname!="IHVCronJobRunNearDeadline",alertname=~"IHV.+",'
        'cronjob!="ihv-prometheus-alert-email"}'
    )
    assert calls[1][1] == [
        ("type", "alert"),
        ("match[]", '{team="ihv"}'),
    ]
    assert calls[0][2] == 10


def test_scoped_query_retries_transport_failures(monkeypatch) -> None:
    attempts = 0
    delays: list[float] = []

    def fake_fetch_once(
        settings: prometheus_alert_query.PrometheusAlertQuerySettings,
    ) -> list[dict[str, object]]:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise OSError("temporary query failure")
        return []

    monkeypatch.setenv("PROMETHEUS_ALERT_FETCH_ATTEMPTS", "3")
    monkeypatch.setenv("PROMETHEUS_ALERT_RETRY_DELAY_SECONDS", "0.25")
    monkeypatch.setattr(prometheus_alert_query, "_fetch_once", fake_fetch_once)
    monkeypatch.setattr(prometheus_alert_query.time, "sleep", delays.append)

    assert (
        prometheus_alert_query.fetch_firing_alerts(
            namespaces=("nrp-thingsboard",),
            team="ihv",
        )
        == []
    )
    assert attempts == 3
    assert delays == [0.25, 0.25]


def test_bridge_sends_new_failure_and_resolved_recovery_through_shared_sender(
    monkeypatch,
) -> None:
    old_name = "IHVInfluxDBQueryErrorsWarning[service=primary]"
    current_alert = _alert(
        "IHVWorkloadMemoryCritical",
        pod="thingsboard-native-core-abc",
    )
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
    calls: list[dict[str, object]] = []

    class FakeStore:
        def load(self) -> dict[str, object]:
            return json.loads(json.dumps(state))

    monkeypatch.setattr(bridge, "_state_store", lambda: FakeStore())
    monkeypatch.setattr(
        bridge,
        "_fetch_alerts",
        lambda: [current_alert],
    )
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "1")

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
    assert calls[1]["details"] == current_alert
    assert "details_file" not in calls[1]


def test_transition_dispatch_delegates_json_artifacts_to_the_shared_sender(
    monkeypatch,
) -> None:
    """Pass firing-record JSON to the sender without creating a bridge-owned file."""

    calls: list[tuple[object, object]] = []
    direct_calls: list[object] = []
    details = {"labels": {"alertname": "IHVWorkloadMemoryWarning"}}

    monkeypatch.setattr(
        bridge,
        "_send_transition_with_json_details",
        lambda transition, payload: calls.append((transition, payload)) or 7,
    )
    monkeypatch.setattr(
        bridge,
        "send_transition",
        lambda transition: direct_calls.append(transition) or 0,
    )

    assert (
        bridge._send_transition(
            namespace="ihv-cenic",
            resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
            resource_name="IHVWorkloadMemoryWarning[pod=map-1]",
            status="failing",
            reason="memory pressure",
            details=details,
        )
        == 7
    )
    assert direct_calls == []
    assert len(calls) == 1
    transition, payload = calls[0]
    assert payload == details
    assert transition.namespace == "ihv-cenic"
    assert transition.state_owner_namespace == bridge.DEFAULT_NAMESPACE
    assert transition.state_owner_resource_type == "cronjob"
    assert transition.state_owner_resource_name == bridge.DEFAULT_STATE_OWNER_NAME


def test_bridge_requires_consecutive_missing_reads_before_recovery(monkeypatch) -> None:
    resource_name = "IHVCronJobRunFailed[cronjob=archive-deadman]"
    state = {
        "version": 1,
        "resources": {
            resource_key(
                "nrp-thingsboard",
                prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                resource_name,
            ): {
                "namespace": "nrp-thingsboard",
                "resource_type": prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                "resource_name": resource_name,
                "status": "failing",
            }
        },
    }
    store = _FakeStore(state)
    calls: list[dict[str, str]] = []
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "3")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: [])
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0
    assert calls == []
    assert set(store.state["prometheus_alert_recovery_candidates"].values()) == {2}

    assert bridge.run_bridge() == 0
    assert [(call["resource_name"], call["status"]) for call in calls] == [
        (resource_name, "ok")
    ]
    assert "prometheus_alert_recovery_candidates" not in store.state


def test_bridge_cancels_pending_recovery_when_series_reappears(monkeypatch) -> None:
    alert = _alert("IHVCronJobRunFailed", pod="archive-deadman")
    resource_name = prometheus_alert_contract.alert_resource_name(alert)
    state = {
        "version": 1,
        "resources": {
            resource_key(
                "nrp-thingsboard",
                prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                resource_name,
            ): {
                "namespace": "nrp-thingsboard",
                "resource_type": prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                "resource_name": resource_name,
                "status": "failing",
            }
        },
    }
    store = _FakeStore(state)
    fetched: list[list[dict[str, object]]] = [[], [alert], []]
    calls: list[dict[str, str]] = []
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "3")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: fetched.pop(0))
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0
    assert calls == []
    assert set(store.state["prometheus_alert_recovery_candidates"].values()) == {1}


def test_bridge_records_api_outage_without_failing_each_scheduled_job(
    monkeypatch,
) -> None:
    calls: list[dict[str, str]] = []
    store = _FakeStore()
    monkeypatch.setenv("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES", "3")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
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

    assert [bridge.run_bridge() for _ in range(3)] == [0, 0, 0]
    assert len(calls) == 1
    assert calls[0]["resource_type"] == bridge.BRIDGE_RESOURCE_TYPE
    assert calls[0]["status"] == "failing"
    assert "3 consecutive scheduled checks" in calls[0]["reason"]
    assert store.state["prometheus_alert_fetch"] == {"consecutive_failures": 3}


def test_bridge_clears_transient_query_failure_without_outage_transition(
    monkeypatch,
) -> None:
    store = _FakeStore(
        {
            "version": 1,
            "resources": {},
            "prometheus_alert_fetch": {"consecutive_failures": 1},
        }
    )
    calls: list[dict[str, str]] = []
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: [])
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert bridge.run_bridge() == 0
    assert "prometheus_alert_fetch" not in store.state
    assert calls == []


def test_bridge_propagates_api_outage_transition_failure(monkeypatch) -> None:
    store = _FakeStore()
    monkeypatch.setenv("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES", "1")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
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
    calls: list[tuple[bridge.AlertTransition, bridge.AlertTransition]] = []
    monkeypatch.setattr(
        bridge,
        "_send_delivery_validation_pair",
        lambda failure, recovery: calls.append((failure, recovery)) or 0,
    )

    assert bridge.main(["--validate-delivery"]) == 0
    assert len(calls) == 1
    failure, recovery = calls[0]
    assert failure.status == "failing"
    assert recovery.status == "ok"
    assert failure.resource_name == "intentional-delivery-test"
    assert recovery.resource_name == failure.resource_name


def test_bridge_manifest_is_minimally_privileged_and_guaranteed() -> None:
    documents = _documents()
    role = next(document for document in documents if document["kind"] == "Role")
    cronjob = next(document for document in documents if document["kind"] == "CronJob")
    rule = role["rules"][0]
    job_spec = cronjob["spec"]["jobTemplate"]["spec"]
    pod_spec = job_spec["template"]["spec"]
    container = pod_spec["containers"][0]
    environment = {entry["name"]: entry for entry in container["env"]}

    assert rule == {
        "apiGroups": ["batch"],
        "resources": ["cronjobs"],
        "resourceNames": ["ihv-prometheus-alert-email"],
        "verbs": ["get", "patch"],
    }
    assert cronjob["spec"]["schedule"] == "* * * * *"
    assert cronjob["spec"]["suspend"] is False
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    fetch_attempts = int(environment["PROMETHEUS_ALERT_FETCH_ATTEMPTS"]["value"])
    fetch_timeout = int(environment["PROMETHEUS_ALERT_TIMEOUT_SECONDS"]["value"])
    retry_delay = int(environment["PROMETHEUS_ALERT_RETRY_DELAY_SECONDS"]["value"])
    audit_attempts = int(environment["FAILURE_ALERT_AUDIT_ATTEMPTS"]["value"])
    audit_timeout = int(environment["FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS"]["value"])
    audit_retry_delay = int(environment["FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS"]["value"])
    bounded_network_seconds = (
        fetch_attempts * fetch_timeout
        + (fetch_attempts - 1) * retry_delay
        + int(environment["SMTP_TIMEOUT_SECONDS"]["value"])
        + 2 * (audit_attempts * audit_timeout + (audit_attempts - 1) * audit_retry_delay)
    )
    assert job_spec["activeDeadlineSeconds"] == 360
    assert job_spec["activeDeadlineSeconds"] >= bounded_network_seconds + 250
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"] == [
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": [
                "k8s-chase-ci-05.calit2.optiputer.net",
                "gpn-cisco1-nautilus.greatplains.net",
                "gpn-cisco2-nautilus.greatplains.net",
                "gpn-fiona-mizzou-7.rnet.missouri.edu",
                "pas.pitt.net.internet2.edu",
                "pas.hart2.net.internet2.edu",
                "hcc-chase-shor-c4705.unl.edu",
                "hcc-nrp-sec-c1109.unl.edu",
                "hcc-nrp-shor-c5834.unl.edu",
                "nautilus01.hsrn.nyu.edu",
                "nautilus02.hsrn.nyu.edu",
                "bak-hpc1.csub.edu",
                "bak-hpc2.csub.edu",
                "k8s-3090-01.clemson.edu",
                "k8s-3090-01.usd.edu",
                "ry-gpu-15.sdsc.optiputer.net",
                "ry-gpu-16.sdsc.optiputer.net",
            ],
        }
    ]
    assert container["image"] == (
        "python:3.14.7-slim-trixie@"
        "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4"
    )
    assert container["resources"]["requests"] == container["resources"]["limits"]
    assert container["resources"]["limits"] == {"cpu": "25m", "memory": "64Mi"}
    assert environment["PROMETHEUS_ALERT_QUERY"]["value"] == (
        'ALERTS{alertstate="firing",namespace=~"(ihv-cenic|nrp-thingsboard)",team="ihv",'
        'alertname!="IHVCronJobRunNearDeadline",alertname=~"IHV.+",'
        'cronjob!="ihv-prometheus-alert-email"}'
    )
    assert environment["PROMETHEUS_ALERT_NAMESPACES"]["value"] == ("nrp-thingsboard,ihv-cenic")
    assert environment["PROMETHEUS_ALERT_CONSECUTIVE_FAILURES"]["value"] == "3"
    assert environment["PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS"]["value"] == "3"
    assert environment["FAILURE_ALERT_STATE_BACKEND"]["value"] == ("kubernetes-annotation")
    assert environment["SEND_RECOVERY_ALERTS"]["value"] == "1"
    assert environment["FAILURE_ALERT_NOTIFICATIONS_ENABLED"]["value"] == "1"
    assert environment["FAILURE_ALERT_AUDIT_REQUIRED"]["value"] == "1"
    assert environment["FAILURE_ALERT_AUDIT_URL"]["value"].endswith(
        "/chirpstack-integration?event=alert_delivery"
    )
    assert environment["FAILURE_ALERT_AUDIT_TOKEN"]["valueFrom"]["secretKeyRef"] == {
        "name": "ihv-chirpstack-archive-deadman-token",
        "key": "SENSOR_INGESTION_TOKEN",
    }
    assert container["envFrom"] == [{"secretRef": {"name": "ihv-prometheus-email-smtp"}}]


def test_reconciler_stages_shared_alert_harness_and_copies_smtp_secret() -> None:
    source = RECONCILER.read_text(encoding="utf-8")
    validator = VALIDATOR.read_text(encoding="utf-8")
    makefile = MAKEFILE.read_text(encoding="utf-8")
    asset_owner = ASSET_OWNER.read_text(encoding="utf-8")

    assert "failure_alert_asset_paths" in source
    assert "scripts/prometheus_alert_contract.py" in asset_owner
    assert "scripts/prometheus_alert_query.py" in asset_owner
    assert "scripts/k8s_failure_alert_audit.py" in asset_owner
    assert "ihv-prometheus-alert-email-scripts" in source
    assert "jhub-hub-restart-email" in source
    assert "ihv-prometheus-email-smtp" in source
    assert "prometheus-email-bridge.yaml" in source
    assert 'args = ["--validate-delivery"]' in validator
    assert ".metadata.ownerReferences" in validator
    assert "ttlSecondsAfterFinished = 3600" in validator
    assert "thingsboard-influxdb-monitoring-email-test:" in makefile


def test_alert_harness_assets_include_transitive_python_dependencies() -> None:
    """Keep staged alert modules importable from the deployed ConfigMap."""

    proc = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; failure_alert_asset_paths',
            "bash",
            str(ASSET_OWNER),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert proc.returncode == 0, proc.stderr
    assert "scripts/time_helpers.py" in proc.stdout.splitlines()


def test_delivery_audit_query_is_bounded_and_credential_safe() -> None:
    source = AUDIT_QUERY.read_text(encoding="utf-8")

    assert "event_type = 'alert_delivery'" in source
    assert "deliveryStatus" in source
    assert "smtpAcceptedAt" in source
    assert "--limit must be an integer from 1 through 1000" in source
    assert 'exec -i "$postgres_resource"' in source
    assert "map-postgis-credentials" not in source
    assert "PGPASSWORD" not in source
