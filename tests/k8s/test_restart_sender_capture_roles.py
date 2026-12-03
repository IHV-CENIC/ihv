"""Restart senders that use the Bash wrapper can read what their failure capture collects."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
SCAN_ROOTS = ("ingestion", "k8s", "map", "notebooks", "sensors", "storage", "yolo")
WRAPPER = "/scripts/k8s/failure_logging/wrap_k8s_job_with_logging.sh"
# k8s_failure_log_capture.sh runs describe and rollout status on the target, lists its rollout
# history and Pods by selector, then runs describe, logs, and previous logs for each Pod.
# Each RESOURCE_TYPE maps to its target kind and its rollout history kind.
CONTROLLERS = {
    "deployment": ("deployments", "replicasets"),
    "statefulset": ("statefulsets", "controllerrevisions"),
}
READ_VERBS = ("get", "list", "watch")
CAPTURE_READS = {
    ("", "pods", "get"),
    ("", "pods", "list"),
    ("", "pods/log", "get"),
    ("", "events", "list"),
}


def _resource_type(cronjob: dict) -> str | None:
    """Return the `RESOURCE_TYPE` of a CronJob that the Bash wrapper runs, else None.

    A partial CronJob, such as a patch file, has no containers and returns None.
    """
    template = (
        cronjob.get("spec", {}).get("jobTemplate", {}).get("spec", {}).get("template", {})
    )
    containers = template.get("spec", {}).get("containers") or [{}]
    if (containers[0].get("command") or [""])[0] != WRAPPER:
        return None
    env = {item["name"]: item.get("value") for item in containers[0].get("env", [])}
    return env.get("RESOURCE_TYPE")


def _restart_senders() -> list[tuple[str, str, dict]]:
    """Find each wrapped CronJob that captures a controller, with its type and Role."""
    senders: list[tuple[str, str, dict]] = []
    for top in SCAN_ROOTS:
        for directory, subdirectories, files in os.walk(ROOT / top):
            subdirectories[:] = sorted(
                name
                for name in subdirectories
                if not name.startswith(".") and name != "node_modules"
            )
            for name in sorted(files):
                if not name.endswith(".yaml"):
                    continue
                path = Path(directory) / name
                docs = [
                    doc
                    for doc in yaml.safe_load_all(path.read_text())
                    if isinstance(doc, dict)
                ]
                for doc in docs:
                    resource_type = (
                        _resource_type(doc) if doc.get("kind") == "CronJob" else None
                    )
                    if resource_type not in CONTROLLERS:
                        continue
                    role = next(item for item in docs if item.get("kind") == "Role")
                    senders.append((str(path.relative_to(ROOT)), resource_type, role))
    return senders


SENDERS = _restart_senders()


def _granted(role: dict) -> set[tuple[str, str, str]]:
    """Expand Role rules into (API group, resource, verb) grants."""
    return {
        (group, resource, verb)
        for rule in role["rules"]
        for group in rule["apiGroups"]
        for resource in rule["resources"]
        for verb in rule["verbs"]
    }


def test_scan_finds_the_restart_senders() -> None:
    """The scan finds the known restart senders, so the Role checks below are not empty."""
    assert {manifest for manifest, _, _ in SENDERS} >= {
        "map/k8s/postgis-restart.yaml",
        "map/k8s/stac-api-restart.yaml",
    }


@pytest.mark.parametrize(("manifest", "resource_type", "role"), SENDERS)
def test_restart_role_grants_every_capture_read(
    manifest: str, resource_type: str, role: dict
) -> None:
    """A failed restart saves its workload's rollout history, Pods, logs, and events."""
    target, history = CONTROLLERS[resource_type]
    needed = {("apps", target, verb) for verb in READ_VERBS}
    needed |= {("apps", history, "list")} | CAPTURE_READS
    assert needed - _granted(role) == set(), manifest


@pytest.mark.parametrize(("manifest", "resource_type", "role"), SENDERS)
def test_restart_role_writes_only_by_patching_its_target(
    manifest: str, resource_type: str, role: dict
) -> None:
    """The Role writes only by patching its target kind and holds no wildcard."""
    for rule in role["rules"]:
        assert "*" not in rule["apiGroups"] + rule["resources"] + rule["verbs"], manifest
    writes = {grant for grant in _granted(role) if grant[2] not in READ_VERBS}
    assert writes == {("apps", CONTROLLERS[resource_type][0], "patch")}, manifest
