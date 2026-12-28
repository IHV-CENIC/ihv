"""Regression coverage for the PurpleAir Kubernetes collector deployment."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from common.io import kubectl
from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest
from k8s.failure_logging import run_with_python_failure_logging as failure_wrapper
from sensors.purpleair import deployment, service
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import (
    NORTH_AMERICA_EXPRESSION,
    manifest_documents,
    pod_spec_of,
)


def _documents(path: Path) -> dict[str, dict[str, Any]]:
    """Return a manifest's documents by kind."""

    return {d["kind"]: d for d in manifest_documents(path)}


def _pod() -> dict[str, Any]:
    return pod_spec_of(_documents(deployment.MANIFEST_PATH)["Deployment"])


def _option(command: list[str], name: str) -> int:
    return int(command[command.index(name) + 1])


def test_deployment_runs_one_non_root_pod_with_private_environment() -> None:
    """Keep one West-preferred, non-root collector Pod with the Secret, never two at once."""

    manifest = _documents(deployment.MANIFEST_PATH)["Deployment"]
    labels = {
        "app.kubernetes.io/name": "ihv-purpleair-sync",
        "app.kubernetes.io/component": "telemetry-ingestion",
    }
    assert manifest["metadata"] == {
        "name": "ihv-purpleair-sync",
        "namespace": "ihv-cenic",
        "labels": labels,
    }
    assert manifest["spec"]["replicas"] == 1
    assert manifest["spec"]["strategy"] == {"type": "Recreate"}
    assert manifest["spec"]["selector"]["matchLabels"] == {
        "app.kubernetes.io/name": "ihv-purpleair-sync"
    }
    assert manifest["spec"]["template"]["metadata"]["labels"] == labels
    pod = pod_spec_of(manifest)
    container = pod["containers"][0]
    assert "restartPolicy" not in pod
    assert container["envFrom"] == [{"secretRef": {"name": deployment.SECRET_NAME}}]
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert pod["securityContext"]["runAsNonRoot"] is True
    affinity = pod["affinity"]["nodeAffinity"]
    assert affinity["preferredDuringSchedulingIgnoredDuringExecution"][0]["preference"] == {
        "matchExpressions": [
            {"key": "topology.kubernetes.io/region", "operator": "In", "values": ["us-west"]}
        ]
    }
    assert affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"][0][
        "matchExpressions"
    ] == [
        NORTH_AMERICA_EXPRESSION,
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": load_manifest(NODE_MANIFEST)["profiles"]["purpleair"],
        },
    ]
    assert pod["automountServiceAccountToken"] is False
    assert {v["name"] for v in pod["volumes"]} == {"failure-code", "failure-temporary"}
    assert not any("persistentVolumeClaim" in v or "configMap" in v for v in pod["volumes"])
    assert pod["volumes"][1]["emptyDir"]["sizeLimit"] == "8Mi"
    assert container["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }
    assert_pinned(container["image"], OUR_REGISTRY + "ihv-environmental-collectors")


def test_each_cycle_runs_the_wrapped_one_shot_sync_with_bounded_capture() -> None:
    """Run the unchanged one-shot sync in the failure wrapper, which saves a failed log."""

    pod = _pod()
    container = pod["containers"][0]
    command = container["command"]
    split = command.index("--")
    assert command[:3] == ["python", "-m", "sensors.purpleair.service"]
    assert command[split + 1 :] == [
        "python",
        "/failure-code/failure-logging.pyz",
        "--",
        "python",
        "-m",
        "sensors.purpleair.sync",
    ]
    environment = {item["name"]: item for item in container["env"]}
    assert environment["PERSIST_COMMAND_LOGS_ONLY"]["value"] == "1"
    assert environment["PERSIST_FAILURE_LOGS"]["value"] == "1"
    assert environment["PERSIST_HELPER_TIMEOUT_SECONDS"]["value"] == "30"
    assert environment["SEND_FAILURE_ALERTS"]["value"] == "0"
    assert environment["PERSIST_LOG_MAX_BYTES"]["value"] == "1048576"
    redacted = environment["PERSIST_LOG_REDACT_ENV"]["value"].split(",")
    assert {"PURPLEAIR_API_KEY", "AWS_SECRET_ACCESS_KEY", "INFLUXDB_TOKEN"} <= set(redacted)
    assert environment["RESOURCE_TYPE"]["value"] == "deployment"
    assert environment["RESOURCE_NAME"]["value"] == "ihv-purpleair-sync"
    assert environment["POD_UID"]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.uid"
    installer = pod["initContainers"][0]
    assert_pinned(installer["image"], OUR_REGISTRY + "ihv-failure-runtime")
    assert installer["securityContext"]["runAsNonRoot"] is True
    assert installer["command"] == [
        "cp",
        "/opt/ihv-runtime/failure-logging.pyz",
        "/failure-code/failure-logging.pyz",
    ]
    assert any(
        m.get("readOnly") for m in container["volumeMounts"] if m["name"] == "failure-code"
    )


def test_cycle_limits_fit_the_interval_the_wrapper_and_the_pod_grace() -> None:
    """Give a stopped cycle time to save its log, and end it before the next boundary."""

    pod = _pod()
    container = pod["containers"][0]
    command = container["command"]
    environment = {item["name"]: item.get("value") for item in container["env"]}
    interval = _option(command, "--interval-seconds")
    limit = _option(command, "--timeout-seconds")
    grace = _option(command, "--term-grace-seconds")
    # After SIGTERM the wrapper stops the sync within its grace, waits up to twice for its
    # output readers, and then uploads the log.
    wrapper_stop = (
        failure_wrapper._DEFAULT_TERM_GRACE_SECONDS
        + 2 * failure_wrapper._OUTPUT_READER_WAIT_SECONDS
        + int(environment["PERSIST_HELPER_TIMEOUT_SECONDS"])
    )
    assert interval == 600
    assert wrapper_stop < grace
    assert limit + grace < interval
    assert grace < pod["terminationGracePeriodSeconds"]


def test_liveness_probe_reads_the_service_loop_check() -> None:
    """Point the kubelet at the loop check on the port the service serves."""

    container = _pod()["containers"][0]
    assert container["ports"] == [{"name": "metrics", "containerPort": 8080}]
    assert _option(container["command"], "--port") == 8080
    probe = container["livenessProbe"]
    assert probe["httpGet"] == {"path": "/livez", "port": "metrics"}
    assert probe["periodSeconds"] * probe["failureThreshold"] >= 60


def test_prometheus_scrapes_the_service_metrics() -> None:
    """Select the collector Pod with a Service and scrape it with a ServiceMonitor."""

    documents = _documents(deployment.MANIFEST_PATH)
    pod_labels = documents["Deployment"]["spec"]["template"]["metadata"]["labels"]
    metrics_service = documents["Service"]
    assert metrics_service["spec"]["selector"].items() <= pod_labels.items()
    assert metrics_service["spec"]["ports"] == [
        {"name": "metrics", "port": 8080, "targetPort": "metrics"}
    ]
    monitor = documents["ServiceMonitor"]
    assert monitor["metadata"]["labels"]["prometheus"] == "k8s"
    assert monitor["spec"]["selector"]["matchLabels"].items() <= (
        metrics_service["metadata"]["labels"].items()
    )
    assert monitor["spec"]["namespaceSelector"] == {"matchNames": ["ihv-cenic"]}
    endpoint = monitor["spec"]["endpoints"][0]
    assert (endpoint["port"], endpoint["path"]) == ("metrics", "/metrics")


def test_alert_rules_use_only_metrics_the_service_publishes() -> None:
    """Alert on a stale success, missing metrics, and restarts, never on one failed cycle."""

    documents = _documents(deployment.MANIFEST_PATH)
    rule = documents["PrometheusRule"]
    assert rule["metadata"]["labels"] == {
        "app.kubernetes.io/part-of": "ihv-observability",
        "prometheus": "k8s",
        "role": "alert-rules",
    }
    alerts = {r["alert"]: r for g in rule["spec"]["groups"] for r in g["rules"]}
    assert set(alerts) == {
        "IHVPurpleAirSyncStale",
        "IHVPurpleAirSyncMetricsMissing",
        "IHVPurpleAirSyncRestarted",
    }
    for alert in alerts.values():
        assert alert["labels"]["team"] == "ihv"
        assert alert["labels"]["runbook"] == "ihv-monitoring"
        assert alert["labels"]["namespace"] == "ihv-cenic"
        assert alert["labels"]["severity"] in {"warning", "critical"}
    stale = alerts["IHVPurpleAirSyncStale"]
    assert "> 1800" in stale["expr"]
    assert stale["labels"]["severity"] == "critical"
    service_name = documents["Service"]["metadata"]["name"]
    assert f'job="{service_name}"' in alerts["IHVPurpleAirSyncMetricsMissing"]["expr"]
    state = service.ServiceState(started_at=1.0)
    state.record("success", 0, 2.0, 3.0)
    published = set(
        re.findall(r"^(ihv_purpleair_sync_[a-z_]+)", state.metrics(), re.MULTILINE)
    )
    used = {
        name
        for alert in alerts.values()
        for name in re.findall(r"ihv_purpleair_sync_[a-z_]+", alert["expr"])
    }
    assert used and used <= published
    keep = documents["ServiceMonitor"]["spec"]["endpoints"][0]["metricRelabelings"][0]
    assert all(re.fullmatch(keep["regex"], name) for name in published)


def test_restart_cronjob_rolls_the_deployment_every_two_days() -> None:
    """Restart the Deployment every two days, between cycles, like the other services."""

    documents = _documents(deployment.RESTART_MANIFEST_PATH)
    cronjob = documents["CronJob"]
    assert cronjob["metadata"]["name"] == "ihv-purpleair-sync-restart"
    minute, hour, *days = cronjob["spec"]["schedule"].split()
    assert days == ["*/2", "*", "*"]
    # Start after the longest possible boundary cycle ends, and 2 minutes before the next one.
    command = _pod()["containers"][0]["command"]
    interval = _option(command, "--interval-seconds")
    longest_cycle = _option(command, "--timeout-seconds") + _option(
        command, "--term-grace-seconds"
    )
    offset = (int(hour) * 3600 + int(minute) * 60) % interval
    assert longest_cycle <= offset <= interval - 120
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    pod = pod_spec_of(cronjob)
    assert pod["serviceAccountName"] == "ihv-purpleair-sync-restart"
    container = pod["containers"][0]
    # The restart reads the current node list from the registry claim.
    assert container["command"][1:] == [
        "/scripts/k8s/nodes/restart_with_current_exclusions.sh",
        "deployment/ihv-purpleair-sync",
    ]
    mounts = {item["name"]: item["mountPath"] for item in container["volumeMounts"]}
    assert mounts["node-exclusions"] == "/registry"
    volumes = {item["name"]: item for item in pod["volumes"]}
    assert volumes["node-exclusions"]["persistentVolumeClaim"] == {
        "claimName": "ihv-node-exclusions",
        "readOnly": True,
    }
    environment = {item["name"]: item for item in container["env"]}
    assert environment["RESOURCE_TYPE"]["value"] == "deployment"
    assert environment["RESOURCE_NAME"]["value"] == "ihv-purpleair-sync"
    role = documents["Role"]
    assert any(
        "deployments" in r["resources"] and "patch" in r["verbs"] for r in role["rules"]
    )
    binding = documents["RoleBinding"]
    assert binding["roleRef"]["name"] == role["metadata"]["name"]
    assert binding["subjects"] == [
        {
            "kind": "ServiceAccount",
            "name": "ihv-purpleair-sync-restart",
            "namespace": "ihv-cenic",
        }
    ]


def test_deploy_stages_secret_without_rendering_it_to_logs(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Compose exact kubectl resources while passing sensitive YAML only over stdin."""

    env_file = tmp_path / "purpleair.env"
    env_file.write_text(
        "\n".join(f"{name}=value" for name in sorted(deployment.REQUIRED_ENVIRONMENT)) + "\n"
    )
    env_file.chmod(0o600)
    calls: list[tuple[list[str], str | None]] = []
    namespaces: list[str | None] = []

    def run(*args: str, namespace: str | None = None, input_text: str | None = None) -> str:
        calls.append((list(args), input_text))
        namespaces.append(namespace)
        if "configmap" in args:
            return "kind: ConfigMap\n"
        if "secret" in args:
            return "kind: Secret\n"
        return ""

    monkeypatch.setattr(kubectl, "run", run)

    deployment.deploy(env_file)

    assert len(calls) == 4
    assert f"--from-env-file={env_file}" in calls[0][0]
    assert namespaces == [deployment.NAMESPACE, None, None, None]
    assert calls[1] == (["apply", "-f", "-"], "kind: Secret\n")
    assert calls[2] == (["apply", "-f", "-"], deployment.MANIFEST_PATH.read_text())
    assert calls[3] == (["apply", "-f", "-"], deployment.RESTART_MANIFEST_PATH.read_text())
