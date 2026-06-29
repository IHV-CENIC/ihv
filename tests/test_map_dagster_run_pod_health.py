"""Regression coverage for Dagster run-pod health checks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "map" / "scripts" / "check_dagster_run_pods.sh"
MANIFEST = REPO_ROOT / "map" / "k8s" / "dagster.yaml"


def _timestamp(epoch_seconds: int) -> str:
    """Return a Kubernetes-style UTC timestamp."""
    return datetime.fromtimestamp(epoch_seconds, timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )


def _write_kubectl_fake(fake_bin: Path, payload_path: Path) -> None:
    """Write a kubectl fake that returns the supplied pod-list JSON."""
    write_executable(
        fake_bin / "kubectl",
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"${KUBECTL_LOG}\"\n"
        "cat \"${KUBECTL_PODS_JSON}\"\n",
    )


def _run_health_script(
    tmp_path: Path,
    pod_payload: dict[str, object],
) -> subprocess.CompletedProcess[str]:
    """Run the health-check script with a fake kubectl response."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    payload_path = tmp_path / "pods.json"
    payload_path.write_text(json.dumps(pod_payload), encoding="utf-8")
    _write_kubectl_fake(fake_bin, payload_path)

    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_LOG": str(kubectl_log),
            "KUBECTL_PODS_JSON": str(payload_path),
            "MAP_DAGSTER_RUN_POD_HEALTH_NOW_EPOCH": "1700000000",
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "PYTHON": sys.executable,
        }
    )
    return subprocess.run(
        [str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def test_dagster_run_pod_health_passes_for_running_and_young_pending_pods(
    tmp_path: Path,
) -> None:
    """Do not alert for healthy run pods or a newly created pending pod."""
    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-run-good",
                        "creationTimestamp": _timestamp(1699999800),
                    },
                    "status": {"phase": "Running", "containerStatuses": []},
                },
                {
                    "metadata": {
                        "name": "dagster-run-new",
                        "creationTimestamp": _timestamp(1699999600),
                    },
                    "status": {"phase": "Pending"},
                },
            ]
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert "Checked 2 Dagster run pod(s)" in proc.stdout
    assert (
        "--field-selector status.phase!=Succeeded,status.phase!=Failed"
        in (tmp_path / "kubectl.log").read_text(encoding="utf-8")
    )


def test_dagster_run_pod_health_fails_for_image_pull_and_old_pending(
    tmp_path: Path,
) -> None:
    """Alert when run pods are stuck in image-pull or scheduling states."""
    proc = _run_health_script(
        tmp_path,
        {
            "items": [
                {
                    "metadata": {
                        "name": "dagster-run-image",
                        "creationTimestamp": _timestamp(1699999000),
                    },
                    "status": {
                        "phase": "Pending",
                        "containerStatuses": [
                            {
                                "name": "dagster",
                                "image": "registry.example/missing:tag",
                                "state": {
                                    "waiting": {
                                        "reason": "ImagePullBackOff",
                                        "message": "failed to pull image",
                                    }
                                },
                            }
                        ],
                    },
                },
                {
                    "metadata": {
                        "name": "dagster-run-unscheduled",
                        "creationTimestamp": _timestamp(1699998000),
                    },
                    "status": {
                        "phase": "Pending",
                        "conditions": [
                            {
                                "type": "PodScheduled",
                                "status": "False",
                                "reason": "Unschedulable",
                                "message": "0/3 nodes are available",
                            }
                        ],
                    },
                },
            ]
        },
    )

    assert proc.returncode == 1
    assert "Dagster run pod health check found 3 issue(s):" in proc.stderr
    assert "pod/dagster-run-image container=dagster waiting=ImagePullBackOff" in proc.stderr
    assert "pod/dagster-run-unscheduled phase=Pending" in proc.stderr
    assert "reason=Unschedulable" in proc.stderr


def test_dagster_manifest_wires_run_pod_health_cronjob_and_launcher_limits() -> None:
    """Keep launcher recovery bounds and health-check alert wiring in the manifest."""
    documents = [document for document in yaml.safe_load_all(MANIFEST.read_text()) if document]
    instance = next(
        item
        for item in documents
        if item.get("kind") == "ConfigMap"
        and item["metadata"]["name"] == "map-dagster-instance"
    )
    instance_config = yaml.safe_load(instance["data"]["dagster.yaml"])
    job_spec_config = instance_config["run_launcher"]["config"]["run_k8s_config"][
        "job_spec_config"
    ]

    assert job_spec_config["backoff_limit"] == 2
    assert job_spec_config["active_deadline_seconds"] == 21600
    assert job_spec_config["ttl_seconds_after_finished"] == 86400

    cronjob = next(
        item
        for item in documents
        if item.get("kind") == "CronJob"
        and item["metadata"]["name"] == "map-dagster-run-pod-health"
    )
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod_spec["containers"][0]
    volume_names = {volume["name"]: volume for volume in pod_spec["volumes"]}
    env = {item["name"]: item for item in container["env"]}

    assert cronjob["spec"]["schedule"] == "*/10 * * * *"
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    assert cronjob["spec"]["jobTemplate"]["spec"]["backoffLimit"] == 0
    assert pod_spec["serviceAccountName"] == "map-dagster"
    assert container["command"] == [
        "python3",
        "/scripts/run_with_python_failure_logging.py",
        "--",
        "/map-health/check_dagster_run_pods.sh",
    ]
    assert env["MAP_DAGSTER_RUN_POD_SELECTOR"]["value"] == "app=map-dagster-run"
    assert env["MAP_DAGSTER_RUN_POD_FIELD_SELECTOR"]["value"] == (
        "status.phase!=Succeeded,status.phase!=Failed"
    )
    assert env["MAP_DAGSTER_RUN_POD_MAX_PENDING_SECONDS"]["value"] == "900"
    assert env["RESOURCE_TYPE"]["value"] == "pod"
    assert volume_names["failure-logging-scripts"]["configMap"]["name"] == (
        "k8s-failure-logging-scripts"
    )
    assert volume_names["health-scripts"]["configMap"]["name"] == (
        "map-dagster-health-scripts"
    )
