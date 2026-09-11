"""Contracts for the scheduled Dagster service restart."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "ingestion/dagster/k8s/dagster-restart.yaml"


def _documents() -> list[dict[str, Any]]:
    """Load the object documents from the Dagster restart manifest."""

    return [document for document in yaml.safe_load_all(MANIFEST.read_text()) if document]


def test_restart_job_clears_stale_hostname_pins_and_does_not_retry() -> None:
    """Clear both hostname pins, scale each Deployment back, and never retry the Job."""

    cronjob = next(document for document in _documents() if document["kind"] == "CronJob")
    job_spec = cronjob["spec"]["jobTemplate"]["spec"]
    assert job_spec["backoffLimit"] == 0
    assert job_spec["activeDeadlineSeconds"] == 2400

    container = job_spec["template"]["spec"]["containers"][0]
    command = container["command"][-1]
    assert 'clear_hostname_pin "map-dagster-daemon"' in command
    assert 'clear_hostname_pin "map-dagster-webserver"' in command
    assert "/spec/template/spec/nodeSelector/kubernetes.io~1hostname" in command
    assert "scale deployment/map-dagster-webserver --replicas=1" in command
    assert "scale deployment/map-dagster-daemon --replicas=1" in command
    assert "ReadWriteOnce" not in command

    env_names = {item["name"] for item in container["env"]}
    assert "DETACH_GRACE_SECONDS" not in env_names


def test_restart_service_account_can_patch_deployment_templates() -> None:
    """Give the restart Role the patch verb it needs on Deployments."""

    role = next(document for document in _documents() if document["kind"] == "Role")
    deployment_rule = next(
        rule for rule in role["rules"] if rule["resources"] == ["deployments"]
    )
    assert "patch" in deployment_rule["verbs"]
