"""Manifest contracts for the scheduled Dagster run-pod health check."""

from __future__ import annotations

from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / "ingestion/dagster/k8s/dagster.yaml"
HEALTH_MANIFEST = REPO_ROOT / "ingestion/dagster/k8s/dagster-run-pod-health.yaml"


def test_dagster_manifest_wires_run_pod_health_and_launcher_lifecycle() -> None:
    """Keep launcher recovery bounds and health-check alert wiring in the manifest."""
    manifest_text = MANIFEST.read_text()
    documents = [document for document in yaml.safe_load_all(manifest_text) if document]
    instance = next(
        item
        for item in documents
        if item.get("kind") == "ConfigMap"
        and item["metadata"]["name"] == "map-dagster-instance-west-v2"
    )
    instance_config = yaml.safe_load(instance["data"]["dagster.yaml"])
    run_monitoring_config = instance_config["run_monitoring"]
    launcher_config = instance_config["run_launcher"]["config"]
    job_spec_config = launcher_config["run_k8s_config"]["job_spec_config"]

    assert run_monitoring_config == {
        "enabled": True,
        "poll_interval_seconds": 60,
        "start_timeout_seconds": 43500,
    }
    assert job_spec_config["backoff_limit"] == 2
    assert job_spec_config["active_deadline_seconds"] == 43200
    assert job_spec_config["ttl_seconds_after_finished"] == 86400
    operation_lock_lease = next(
        value
        for value in launcher_config["env_vars"]
        if value.startswith("IHV_MEDIA_OPERATION_LOCK_LEASE_SECONDS=")
    )
    assert operation_lock_lease == "IHV_MEDIA_OPERATION_LOCK_LEASE_SECONDS=46800"
    assert int(operation_lock_lease.partition("=")[2]) == (
        job_spec_config["active_deadline_seconds"] + 3600
    )

    assert not any(item.get("kind") == "CronJob" for item in documents)
    health_documents = [
        document for document in yaml.safe_load_all(HEALTH_MANIFEST.read_text()) if document
    ]
    cronjob = next(
        item
        for item in health_documents
        if item.get("kind") == "CronJob"
        and item["metadata"]["name"] == "map-dagster-run-pod-health"
    )
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod_spec["containers"][0]
    volume_names = {volume["name"]: volume for volume in pod_spec["volumes"]}
    env = {item["name"]: item for item in container["env"]}

    assert cronjob["spec"]["schedule"] == "*/10 * * * *"
    assert cronjob["spec"]["concurrencyPolicy"] == "Replace"
    job_spec = cronjob["spec"]["jobTemplate"]["spec"]
    assert job_spec["backoffLimit"] == 0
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
                "nautilus01.hsrn.nyu.edu",
                "k8s-3090-01.usd.edu",
                "ry-gpu-15.sdsc.optiputer.net",
                "ry-gpu-16.sdsc.optiputer.net",
                "tusk-ps.sox.net",
                "nautilus-ext-gpu01.fullerton.edu",
                "hcc-prp-c5038.unl.edu",
                "hcc-chase-shor-c4709.unl.edu",
            ],
        }
    ]
    assert job_spec["podFailurePolicy"] == {
        "rules": [
            {
                "action": "Ignore",
                "onExitCodes": {
                    "containerName": "run-pod-health",
                    "operator": "In",
                    "values": [255],
                },
            },
            {
                "action": "Ignore",
                "onPodConditions": [
                    {
                        "type": "DisruptionTarget",
                        "status": "True",
                    }
                ],
            },
        ]
    }
    assert pod_spec["serviceAccountName"] == "map-dagster"
    assert pod_spec["automountServiceAccountToken"] is True
    assert container["imagePullPolicy"] == "IfNotPresent"
    assert container["workingDir"] == "/"
    assert container["command"] == [
        "python3",
        "-m",
        "k8s.failure_logging.run_with_python_failure_logging",
        "--",
        "/map-health/check_dagster_run_pods.sh",
    ]
    assert env["MAP_DAGSTER_RUN_POD_SELECTOR"]["value"] == "app=map-dagster-run"
    assert env["MAP_DAGSTER_RUN_POD_FIELD_SELECTOR"]["value"] == (
        "status.phase!=Succeeded,status.phase!=Failed"
    )
    assert env["MAP_DAGSTER_RUN_POD_MAX_PENDING_SECONDS"]["value"] == "900"
    assert env["MAP_DAGSTER_RUN_POD_KUBECTL_REQUEST_TIMEOUT"]["value"] == "30s"
    assert env["MAP_DAGSTER_RUN_POD_KUBECTL_ATTEMPTS"]["value"] == "3"
    assert env["MAP_DAGSTER_RUN_POD_SCHEDULE_MAX_AGE_SECONDS"]["value"] == "240"
    assert env["MAP_DAGSTER_RUN_POD_JOB_NAME"]["valueFrom"]["fieldRef"]["fieldPath"] == (
        "metadata.labels['batch.kubernetes.io/job-name']"
    )
    assert env["MAP_DAGSTER_RUN_POD_TOKEN_MAX_AGE_SECONDS"]["value"] == "300"
    assert env["RESOURCE_TYPE"]["value"] == "pod"
    assert env["RESOURCE_NAME"]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.name"
    assert env["ALERT_RESOURCE_TYPE"]["value"] == "cronjob"
    assert env["ALERT_RESOURCE_NAME"]["value"] == "map-dagster-run-pod-health"
    assert env["FAILURE_ALERT_STATE_BACKEND"]["value"] == "kubernetes-annotation"
    assert volume_names["failure-logging-scripts"]["emptyDir"] == {}
    assert pod_spec["initContainers"][0]["name"] == "install-runtime-scripts"
    assert "ihv-failure-runtime@sha256:" in pod_spec["initContainers"][0]["image"]
    assert "health-scripts" not in volume_names
    assert "ihv-operations@sha256:" in container["image"]

    alert_state_role = next(
        item
        for item in documents
        if item.get("kind") == "Role"
        and item["metadata"]["name"] == "map-dagster-health-alert-state"
    )
    cronjob_rule = next(
        rule for rule in alert_state_role["rules"] if rule["resources"] == ["cronjobs"]
    )
    assert cronjob_rule == {
        "apiGroups": ["batch"],
        "resources": ["cronjobs"],
        "resourceNames": ["map-dagster-run-pod-health"],
        "verbs": ["get", "patch"],
    }
    alert_state_binding = next(
        item
        for item in documents
        if item.get("kind") == "RoleBinding"
        and item["metadata"]["name"] == "map-dagster-health-alert-state"
    )
    assert alert_state_binding["subjects"] == [
        {
            "kind": "ServiceAccount",
            "name": "map-dagster",
            "namespace": "ihv-cenic",
        }
    ]
