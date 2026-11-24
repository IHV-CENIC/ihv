"""Contracts for the alert bridge manifest, staged harness, and audit query."""

from __future__ import annotations

from pathlib import Path
import subprocess
from typing import Any

import pytest
import yaml

from k8s.monitoring import prometheus_alert_contract
from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest

ROOT = Path(__file__).parents[2]
MANIFEST = ROOT / "k8s/monitoring/prometheus-email-bridge.yaml"
RECONCILER = ROOT / "k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh"
VALIDATOR = ROOT / "k8s/monitoring/validate_prometheus_email_delivery.sh"
MAKEFILE = ROOT / "Makefile"
ASSET_OWNER = ROOT / "k8s/failure_logging/failure_logging_asset_paths.sh"
AUDIT_QUERY = ROOT / "k8s/monitoring/query_alert_delivery_audit.sh"
AUDIT_QUERY_OWNER = ROOT / "k8s/monitoring/alert_delivery_audit_query.py"


@pytest.mark.parametrize(
    "manifest",
    [
        "map/k8s/postgis-regional-alerts.yaml",
        "sensors/thingsboard/k8s/regional/postgres-alerts.yaml",
        "sensors/influxdb/runtime/timescaledb-alerts.yaml",
    ],
)
def test_database_alerts_enter_the_owned_email_delivery_scope(manifest: str) -> None:
    """Route every database alert through the existing namespace and team selector."""

    document = yaml.safe_load((ROOT / manifest).read_text())
    namespace = document["metadata"]["namespace"]
    alerts = [
        {
            "state": "firing",
            "labels": {"namespace": namespace, "alertname": rule["alert"], **rule["labels"]},
        }
        for group in document["spec"]["groups"]
        for rule in group["rules"]
        if "alert" in rule
    ]

    assert alerts
    selected = prometheus_alert_contract.firing_alerts(
        alerts, namespaces=("ihv-cenic", "nrp-thingsboard"), team="ihv"
    )
    assert list(selected.values()) == alerts
    assert document["metadata"]["labels"]["prometheus"] == "k8s"
    assert document["metadata"]["labels"]["role"] == "alert-rules"


def _documents() -> list[dict[str, Any]]:
    """Return every non-empty YAML document in the deployed bridge manifest."""

    return [document for document in yaml.safe_load_all(MANIFEST.read_text()) if document]


def test_bridge_manifest_is_minimally_privileged_and_guaranteed() -> None:
    """Give the CronJob one narrow Role and keep its guaranteed resource limits."""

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
    profiles = load_manifest(NODE_MANIFEST)["profiles"]
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"] == [
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": profiles["monitoring"],
        },
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": profiles["email-bridge"],
        },
    ]
    assert container["image"] == (
        "python:3.14.7-slim-trixie@"
        "sha256:ce40764625a4ff50df3548277632e7f96c4e77fe75fa848aae9885476e7df5a4"
    )
    assert container["resources"]["requests"] == container["resources"]["limits"]
    assert container["resources"]["limits"] == {"cpu": "1", "memory": "256Mi"}
    assert environment["PROMETHEUS_ALERT_QUERY"]["value"] == (
        'ALERTS{alertstate="firing",namespace=~"(ihv-cenic|nrp-thingsboard)",team="ihv",'
        'alertname!="IHVCronJobRunNearDeadline",alertname=~"IHV.+",'
        'cronjob!="ihv-prometheus-alert-email"}'
    )
    assert environment["PROMETHEUS_ALERT_QUERY_URLS"]["value"].split(",") == [
        f"http://prometheus-k8s-{i}.prometheus-operated.monitoring.svc:9090/api/v1/query"
        for i in range(2)
    ]
    assert environment["PROMETHEUS_ALERT_RULES_URLS"]["value"].split(",") == [
        f"http://prometheus-k8s-{i}.prometheus-operated.monitoring.svc:9090/api/v1/rules"
        for i in range(2)
    ]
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
    assert container["envFrom"] == [
        {"secretRef": {"name": "ihv-prometheus-email-smtp"}},
        {"secretRef": {"name": "ihv-failure-slack", "optional": True}},
    ]


def test_reconciler_uses_image_harness_and_copies_smtp_secret() -> None:
    """Use the image harness and copy the SMTP secret into the target namespace."""

    source = RECONCILER.read_text(encoding="utf-8")
    validator = VALIDATOR.read_text(encoding="utf-8")
    makefile = MAKEFILE.read_text(encoding="utf-8")
    asset_owner = ASSET_OWNER.read_text(encoding="utf-8")

    assert "failure_alert_asset_paths" not in source
    assert "k8s/monitoring/prometheus_alert_contract.py" in asset_owner
    assert "k8s/monitoring/prometheus_alert_query.py" in asset_owner
    assert "k8s/failure_logging/k8s_failure_alert_audit.py" in asset_owner
    assert "ihv-prometheus-alert-email-scripts" not in source
    assert "jhub-hub-restart-email" in source
    assert "ihv-prometheus-email-smtp" in source
    assert "prometheus-email-bridge.yaml" in source
    assert 'args = ["--validate-delivery"]' in validator
    assert ".metadata.ownerReferences" in validator
    assert "ttlSecondsAfterFinished = 3600" in validator
    assert "thingsboard-influxdb-monitoring-email-test:" in makefile


def test_alert_harness_assets_include_transitive_python_dependencies() -> None:
    """Keep image alert modules importable with their dependencies."""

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
    assert "common/values/time_helpers.py" in proc.stdout.splitlines()


def test_delivery_audit_query_is_bounded_and_credential_safe() -> None:
    """Bound the audit query row count and keep credentials out of its source."""

    wrapper = AUDIT_QUERY.read_text(encoding="utf-8")
    source = AUDIT_QUERY_OWNER.read_text(encoding="utf-8")

    assert "event_type = 'alert_delivery'" in source
    assert "deliveryStatus" in source
    assert "smtpAcceptedAt" in source
    assert "--limit must be an integer from 1 through 1000" in source
    assert '"$repo_root/k8s/monitoring/alert_delivery_audit_query.py" "$@"' in wrapper
    assert "map-postgis-credentials" not in source
    assert "PGPASSWORD" not in source
