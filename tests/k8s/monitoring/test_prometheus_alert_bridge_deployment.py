"""Contracts for the alert bridge manifest, staged harness, and audit query."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest
from k8s.monitoring.prometheus_alert_scope import AlertScope
from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest

from k8s.monitoring import prometheus_alert_contract
from tests.support.image_pin_support import assert_pinned
from tests.support.k8s_manifest_support import (
    NORTH_AMERICA_EXPRESSION,
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)

ROOT = Path(__file__).parents[3]
MANIFEST = ROOT / "k8s/monitoring/prometheus-email-bridge.yaml"
RECONCILER = ROOT / "k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh"
VALIDATOR = ROOT / "k8s/monitoring/validate_prometheus_email_delivery.sh"
JOB_FILTER = ROOT / "k8s/monitoring/email_validation_job.jq"
NEW_RUNTIME = f"registry.test/ihv/ihv-failure-runtime@sha256:{'b' * 64}"
MAKEFILE = ROOT / "Makefile"
ASSET_OWNER = ROOT / "k8s/failure_logging/failure_logging_asset_paths.sh"
AUDIT_QUERY = ROOT / "k8s/monitoring/query_alert_delivery_audit.sh"
AUDIT_QUERY_OWNER = ROOT / "k8s/monitoring/alert_delivery_audit_query.py"


@pytest.mark.parametrize(
    "manifest",
    [
        "map/k8s/postgis-regional-alerts.yaml",
        "sensors/thingsboard/k8s/regional/postgres-alerts.yaml",
        "sensors/thingsboard/k8s/native/lorawan-freshness-alerts.yaml",
        "sensors/thingsboard/k8s/native/rule-engine-monitoring.yaml",
        "k8s/monitoring/mac-watchdog-alerts.yaml",
        "sensors/influxdb/runtime/timescaledb-alerts.yaml",
    ],
)
def test_alert_rules_enter_the_owned_email_delivery_scope(manifest: str) -> None:
    """Route every listed alert rule through the existing namespace and team selector."""

    document = manifest_resource(manifest_documents(ROOT / manifest), "PrometheusRule")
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
        alerts, scope=AlertScope(namespaces=("ihv-cenic", "nrp-thingsboard"))
    )
    assert list(selected.values()) == alerts
    assert document["metadata"]["labels"]["prometheus"] == "k8s"
    assert document["metadata"]["labels"]["role"] == "alert-rules"


def test_bridge_manifest_is_minimally_privileged_and_guaranteed() -> None:
    """Give the CronJob one narrow Role and keep its guaranteed resource limits."""

    documents = manifest_documents(MANIFEST)
    role = manifest_resource(documents, "Role")
    cronjob = manifest_resource(documents, "CronJob")
    rule = role["rules"][0]
    job_spec = cronjob["spec"]["jobTemplate"]["spec"]
    pod_spec = pod_spec_of(cronjob)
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
    assert job_spec["activeDeadlineSeconds"] == 600
    assert job_spec["activeDeadlineSeconds"] >= bounded_network_seconds + 250
    profiles = load_manifest(NODE_MANIFEST)["profiles"]
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"] == [
        NORTH_AMERICA_EXPRESSION,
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
    assert_pinned(container["image"], "python", r"3\.14\.\d+-slim-trixie")
    assert container["resources"]["requests"] == container["resources"]["limits"]
    assert container["resources"]["limits"] == {"cpu": "1", "memory": "256Mi"}
    assert environment["PROMETHEUS_ALERT_QUERY"]["value"] == (
        'ALERTS{alertstate="firing",namespace=~"(ihv-cenic|nrp-thingsboard)",team="ihv",'
        'alertname=~"IHV.+",'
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
    assert "k8s/alerting/audit.py" in asset_owner
    assert "ihv-prometheus-alert-email-scripts" not in source
    assert "jhub-hub-restart-email" in source
    assert "ihv-prometheus-email-smtp" in source
    assert "prometheus-email-bridge.yaml" in source
    assert '--arg runtime "${RUNTIME_IMAGE}" -f "${SCRIPT_DIR}/email_validation_job.jq"' in (
        validator
    )
    assert "thingsboard-influxdb-monitoring-email-test:" in makefile


def created_job() -> dict[str, Any]:
    """Return a Job as ``kubectl create job --from`` makes it from the committed bridge."""

    cronjob = manifest_resource(manifest_documents(MANIFEST), "CronJob")
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": "ihv-prometheus-email-validation-1",
            "annotations": {"cronjob.kubernetes.io/instantiate": "manual"},
            "ownerReferences": [{"kind": "CronJob", "name": "ihv-prometheus-alert-email"}],
        },
        "spec": copy.deepcopy(cronjob["spec"]["jobTemplate"]["spec"]),
    }


def validation_job(job: dict[str, Any], runtime: str) -> subprocess.CompletedProcess[str]:
    """Run the job filter of the validation script with jq, as the script runs it."""

    jq = shutil.which("jq")
    if jq is None:
        pytest.skip("jq is required for the filter of the delivery validation")
    return subprocess.run(
        [jq, "--arg", "runtime", runtime, "-f", str(JOB_FILTER)],
        input=json.dumps(job),
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_validation_job_keeps_the_pinned_runtime_without_runtime_image() -> None:
    """The filter frees the Job from its CronJob and asks the bridge for a delivery pair."""

    job = created_job()
    result = validation_job(job, "")

    assert result.returncode == 0, result.stderr
    made = json.loads(result.stdout)
    assert "ownerReferences" not in made["metadata"]
    assert "cronjob.kubernetes.io/instantiate" not in made["metadata"]["annotations"]
    assert made["spec"]["ttlSecondsAfterFinished"] == 3600
    assert made["spec"]["template"]["spec"]["containers"][0]["args"] == ["--validate-delivery"]
    assert (
        made["spec"]["template"]["spec"]["initContainers"]
        == (job["spec"]["template"]["spec"]["initContainers"])
    )


def test_runtime_image_replaces_only_the_runtime_of_the_init_container() -> None:
    """A new runtime qualifies in the bridge, and the bridge container keeps its image."""

    job = created_job()
    other = {"name": "wait", "image": "busybox:1", "command": ["true"]}
    job["spec"]["template"]["spec"]["initContainers"].append(other)
    result = validation_job(job, NEW_RUNTIME)

    assert result.returncode == 0, result.stderr
    pod = json.loads(result.stdout)["spec"]["template"]["spec"]
    assert [c["image"] for c in pod["initContainers"]] == [NEW_RUNTIME, "busybox:1"]
    assert (
        pod["containers"][0]["image"]
        == (job["spec"]["template"]["spec"]["containers"][0]["image"])
    )


def test_runtime_image_without_a_runtime_init_container_fails() -> None:
    """The validation must not pass on the old image when the runtime moved."""

    job = created_job()
    job["spec"]["template"]["spec"]["initContainers"][0]["image"] = "busybox:1"

    result = validation_job(job, NEW_RUNTIME)

    assert result.returncode != 0
    assert "No init container of the bridge uses ihv-failure-runtime." in result.stderr


@pytest.mark.parametrize(
    ("runtime", "refused"),
    [
        ("registry.test/ihv/ihv-failure-runtime:latest", True),
        ("registry.test/ihv/other@sha256:" + "b" * 64, True),
        (NEW_RUNTIME, False),
    ],
)
def test_the_script_checks_runtime_image_before_any_kubectl_call(
    runtime: str, refused: bool, tmp_path: Path
) -> None:
    """A bad RUNTIME_IMAGE stops the script with status 2 before any kubectl call."""

    # The PATH holds only dirname and date, so the script cannot reach kubectl here.
    for tool in ("dirname", "date"):
        found = shutil.which(tool)
        assert found is not None
        (tmp_path / tool).symlink_to(found)
    result = subprocess.run(
        ["/bin/bash", str(VALIDATOR)],
        env={"PATH": str(tmp_path), "RUNTIME_IMAGE": runtime},
        capture_output=True,
        text=True,
        check=False,
    )

    if refused:
        assert result.returncode == 2
        assert "RUNTIME_IMAGE needs REGISTRY/ihv-failure-runtime@sha256:<64 hex>." in (
            result.stderr
        )
    else:
        assert result.returncode != 2
        assert "kubectl: command not found" in result.stderr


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
