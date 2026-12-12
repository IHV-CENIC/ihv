"""Deploy the warning digest like the bridge, with its own state owner and schedule."""

from __future__ import annotations

import io
import os
from pathlib import Path
import subprocess
import sys
from typing import Any
import zipfile

from k8s.failure_logging.failure_logging_runtime import build_runtime_archive
from k8s.monitoring import prometheus_alert_digest as digest
from k8s.monitoring.prometheus_alert_scope import AlertScope
from tests.support.cronjob_monitoring_test_support import _alert_rules, _rule
from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of


ROOT = Path(__file__).resolve().parents[3]
BRIDGE = ROOT / "k8s/monitoring/prometheus-email-bridge.yaml"
MANIFEST = ROOT / "k8s/monitoring/prometheus-alert-digest.yaml"
RECONCILER = ROOT / "k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh"
NAME = "ihv-prometheus-alert-digest"


def _documents(path: Path) -> dict[str, dict[str, Any]]:
    return {d["kind"]: d for d in manifest_documents(path)}


def _pod(path: Path) -> dict[str, Any]:
    return pod_spec_of(_documents(path)["CronJob"])


def _env(container: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {entry["name"]: entry for entry in container["env"]}


def test_digest_has_its_own_narrow_state_owner() -> None:
    """Give the digest a service account whose Role patches only its own CronJob."""
    documents = _documents(MANIFEST)
    assert documents["ServiceAccount"]["metadata"]["name"] == NAME
    assert documents["Role"]["rules"] == [
        {
            "apiGroups": ["batch"],
            "resources": ["cronjobs"],
            "resourceNames": [NAME],
            "verbs": ["get", "patch"],
        }
    ]
    binding = documents["RoleBinding"]
    assert binding["subjects"] == [
        {"kind": "ServiceAccount", "name": NAME, "namespace": "nrp-thingsboard"}
    ]
    assert binding["roleRef"]["name"] == documents["Role"]["metadata"]["name"]
    for document in documents.values():
        assert document["metadata"]["namespace"] == "nrp-thingsboard"
    assert _pod(MANIFEST)["serviceAccountName"] == NAME


def test_digest_runs_every_four_hours_in_pacific_time() -> None:
    """Run at 03, 07, 11, 15, 19, and 23 o'clock Pacific without overlap."""
    cronjob = _documents(MANIFEST)["CronJob"]
    assert cronjob["metadata"]["name"] == NAME
    assert cronjob["spec"]["schedule"] == "0 3,7,11,15,19,23 * * *"
    assert cronjob["spec"]["timeZone"] == "America/Los_Angeles"
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    assert cronjob["spec"]["suspend"] is False
    hours = cronjob["spec"]["schedule"].split()[1]
    assert tuple(int(hour) for hour in hours.split(",")) == digest.DIGEST_HOURS
    assert str(digest.DIGEST_TIMEZONE) == cronjob["spec"]["timeZone"]


def test_digest_pod_matches_the_bridge_runtime_and_security() -> None:
    """Share the bridge image pins, node exclusions, secrets, and security context."""
    bridge, pod = _pod(BRIDGE), _pod(MANIFEST)
    for key in ("securityContext", "affinity", "volumes", "restartPolicy"):
        assert pod[key] == bridge[key], key
    assert pod["initContainers"] == bridge["initContainers"]
    container, source = pod["containers"][0], bridge["containers"][0]
    for key in (
        "image",
        "securityContext",
        "envFrom",
        "volumeMounts",
        "resources",
        "workingDir",
    ):
        assert container[key] == source[key], key
    assert container["command"] == source["command"][:-1] + [
        "k8s.monitoring.prometheus_alert_digest"
    ]


SHARED_ENV = (
    "PYTHONPATH",
    "PYTHONDONTWRITEBYTECODE",
    "PROMETHEUS_ALERT_QUERY_URL",
    "PROMETHEUS_ALERT_RULES_URL",
    "PROMETHEUS_ALERT_QUERY_URLS",
    "PROMETHEUS_ALERT_RULES_URLS",
    "PROMETHEUS_ALERT_NAMESPACE",
    "PROMETHEUS_ALERT_NAMESPACES",
    "PROMETHEUS_ALERT_TEAM",
    "PROMETHEUS_ALERT_TIMEOUT_SECONDS",
    "PROMETHEUS_ALERT_FETCH_ATTEMPTS",
    "PROMETHEUS_ALERT_RETRY_DELAY_SECONDS",
    "FAILURE_ALERT_STATE_BACKEND",
    "FAILURE_ALERT_NOTIFICATIONS_ENABLED",
    "FAILURE_ALERT_AUDIT_REQUIRED",
    "FAILURE_ALERT_AUDIT_URL",
    "FAILURE_ALERT_AUDIT_TOKEN",
    "FAILURE_ALERT_AUDIT_TIMEOUT_SECONDS",
    "FAILURE_ALERT_AUDIT_ATTEMPTS",
    "FAILURE_ALERT_AUDIT_RETRY_DELAY_SECONDS",
    "ALERT_EMAIL_SUBJECT_PREFIX",
    "SMTP_TIMEOUT_SECONDS",
    "POD_NAME",
    "PERSIST_COMMAND_LOGS_ONLY",
    "PERSIST_FAILURE_LOGS",
    "SEND_FAILURE_ALERTS",
    "PERSIST_LOG_MAX_BYTES",
    "PERSIST_LOG_REDACT_ENV",
    "PERSIST_HELPER_TIMEOUT_SECONDS",
    "LOG_S3_BUCKET",
    "LOG_S3_PREFIX",
    "POD_NAMESPACE",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "LOG_S3_ENDPOINT_URL",
)


def test_digest_reuses_the_bridge_delivery_and_audit_settings() -> None:
    """Use the same Prometheus sources, SMTP, Slack, audit, and log settings."""
    bridge = _env(_pod(BRIDGE)["containers"][0])
    env = _env(_pod(MANIFEST)["containers"][0])
    for name in SHARED_ENV:
        assert env[name] == bridge[name], name
    assert env["PROMETHEUS_ALERT_DIGEST_STATE_OWNER"]["value"] == NAME
    assert env["FAILURE_ALERT_NOTIFICATIONS_ENABLED"]["value"] == "1"
    assert env["FAILURE_ALERT_STATE_BACKEND"]["value"] == "kubernetes-annotation"
    namespaces = tuple(env["PROMETHEUS_ALERT_NAMESPACES"]["value"].split(","))
    assert env["PROMETHEUS_ALERT_DIGEST_QUERY"]["value"] == digest.digest_query(
        AlertScope(namespaces=namespaces, team=env["PROMETHEUS_ALERT_TEAM"]["value"])
    )
    assert set(env) == set(SHARED_ENV) | {
        "PROMETHEUS_ALERT_DIGEST_STATE_OWNER",
        "PROMETHEUS_ALERT_DIGEST_QUERY",
    }


# Every credential that the alert senders can read from their environment.
DELIVERY_CREDENTIALS = frozenset(
    {
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
        "SLACK_WEBHOOK_URL",
        "FAILURE_ALERT_WEBHOOK_URL",
        "FAILURE_ALERT_WEBHOOK_TOKEN",
        "FAILURE_ALERT_AUDIT_TOKEN",
    }
)


def test_bridge_and_digest_redact_every_delivery_credential() -> None:
    """Hide each SMTP, Slack, webhook, and audit credential in the saved command log."""
    for path in (BRIDGE, MANIFEST):
        env = _env(_pod(path)["containers"][0])
        redacted = set(env["PERSIST_LOG_REDACT_ENV"]["value"].split(","))
        assert sorted(DELIVERY_CREDENTIALS - redacted) == [], path.name


def test_reconciler_applies_and_checks_the_digest() -> None:
    """Apply the digest manifest with the bridge and confirm its CronJob exists."""
    source = RECONCILER.read_text(encoding="utf-8")
    assert 'readonly DIGEST_MANIFEST="${SCRIPT_DIR}/prometheus-alert-digest.yaml"' in source
    assert 'apply_logged_monitor "${DIGEST_MANIFEST}"' in source
    assert f"cronjob/{NAME}" in source


def test_digest_cronjob_has_failure_staleness_and_deadline_alerts() -> None:
    """Alert on a failed digest run, a long run, and two missed four-hour runs."""
    rules = _rule()["spec"]["groups"][0]["rules"]
    failure = next(
        rule
        for rule in rules
        if rule.get("record") == "ihv:cronjob_last_failed_start_time_seconds:max"
    )
    alerts = {rule["alert"]: rule for rule in _alert_rules()}
    stale = alerts["IHVCronJobLastSuccessStale"]["expr"]
    assert NAME in failure["expr"]
    assert NAME in alerts["IHVCronJobRunNearDeadline"]["expr"]
    assert stale.count(NAME) == 3
    assert (
        f'ihv:cronjob_last_success_age_seconds:max{{namespace="nrp-thingsboard", '
        f'cronjob="{NAME}"}} > 36000'
    ) in stale


def test_runtime_archive_supplies_every_digest_and_contract_module(tmp_path: Path) -> None:
    """Import the bridge and digest from the failure ZIP alone, as their Pods do."""
    payload = build_runtime_archive()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names = set(archive.namelist())
    for module in (
        "k8s/monitoring/prometheus_alert_digest.py",
        "k8s/monitoring/prometheus_alert_contract.py",
        "k8s/monitoring/prometheus_alert_history.py",
        "k8s/failure_logging/send_k8s_alert_digest.py",
    ):
        assert module in names
    path = tmp_path / "failure-logging.pyz"
    path.write_bytes(payload)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import k8s.monitoring.prometheus_alert_email_bridge, "
            "k8s.monitoring.prometheus_alert_digest",
        ],
        env={**os.environ, "PYTHONPATH": str(path)},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
