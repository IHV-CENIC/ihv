"""Contracts for the alert bridge manifest, staged harness, and audit query."""

from __future__ import annotations

from pathlib import Path
import subprocess

import yaml

ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / "dashboard" / "monitoring" / "prometheus-email-bridge.yaml"
RECONCILER = ROOT / "dashboard" / "monitoring" / "reconcile_thingsboard_influxdb_alerts.sh"
VALIDATOR = ROOT / "dashboard" / "monitoring" / "validate_prometheus_email_delivery.sh"
MAKEFILE = ROOT / "Makefile"
ASSET_OWNER = ROOT / "scripts" / "failure_logging_asset_paths.sh"
AUDIT_QUERY = ROOT / "dashboard" / "monitoring" / "query_alert_delivery_audit.sh"


def _documents() -> list[dict[str, object]]:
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
                "nautilus-ext-gpu01.fullerton.edu",
                "hcc-prp-c5038.unl.edu",
                "hcc-chase-shor-c4709.unl.edu",
                "starlightdtn108.scidmz.northwestern.edu",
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
    assert "scripts/prometheus_alert_contract.py" in asset_owner
    assert "scripts/prometheus_alert_query.py" in asset_owner
    assert "scripts/k8s_failure_alert_audit.py" in asset_owner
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
    assert "scripts/time_helpers.py" in proc.stdout.splitlines()


def test_delivery_audit_query_is_bounded_and_credential_safe() -> None:
    """Bound the audit query row count and keep credentials out of its source."""

    source = AUDIT_QUERY.read_text(encoding="utf-8")

    assert "event_type = 'alert_delivery'" in source
    assert "deliveryStatus" in source
    assert "smtpAcceptedAt" in source
    assert "--limit must be an integer from 1 through 1000" in source
    assert 'exec -i "$postgres_resource"' in source
    assert "map-postgis-credentials" not in source
    assert "PGPASSWORD" not in source
