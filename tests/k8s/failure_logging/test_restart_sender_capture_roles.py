"""Restart senders that use the Bash wrapper capture a workload they restart, with its Pods."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource


ROOT = Path(__file__).resolve().parents[3]
SCAN_ROOTS = ("ingestion", "k8s", "map", "notebooks", "sensors", "storage", "vision")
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


class RestartSender(NamedTuple):
    """A CronJob that the Bash wrapper runs, with its capture target and Role."""

    manifest: str
    resource_type: str
    resource_name: str
    script: str
    role: dict


def _manifests() -> Iterator[tuple[str, list[dict]]]:
    """Yield each YAML manifest below the scan roots with its mapping documents."""
    for top in SCAN_ROOTS:
        for directory, subdirectories, files in os.walk(ROOT / top):
            subdirectories[:] = sorted(
                name
                for name in subdirectories
                if not name.startswith(".") and name != "node_modules"
            )
            for name in sorted(files):
                if name.endswith(".yaml"):
                    path = Path(directory) / name
                    documents = manifest_documents(path)
                    # The walk reads every YAML file. Skip documents that are not mappings.
                    yield (
                        str(path.relative_to(ROOT)),
                        [document for document in documents if isinstance(document, dict)],
                    )


def _wrapped_container(document: dict) -> dict:
    """Return the container of a CronJob that the Bash wrapper runs, else an empty dict.

    A partial CronJob, such as a patch file, has no containers and returns an empty dict.
    """
    if document.get("kind") != "CronJob":
        return {}
    template = (
        document.get("spec", {}).get("jobTemplate", {}).get("spec", {}).get("template", {})
    )
    container = (template.get("spec", {}).get("containers") or [{}])[0]
    return container if (container.get("command") or [""])[0] == WRAPPER else {}


def _restart_senders() -> list[RestartSender]:
    """Find each wrapped CronJob that captures a controller."""
    senders: list[RestartSender] = []
    for manifest, docs in _manifests():
        for doc in docs:
            container = _wrapped_container(doc)
            env = {item["name"]: item.get("value") for item in container.get("env", [])}
            if env.get("RESOURCE_TYPE") not in CONTROLLERS:
                continue
            senders.append(
                RestartSender(
                    manifest=manifest,
                    resource_type=env["RESOURCE_TYPE"],
                    resource_name=env["RESOURCE_NAME"],
                    script="\n".join(container["command"][1:] + container.get("args", [])),
                    role=manifest_resource(docs, "Role"),
                )
            )
    return senders


SENDERS = _restart_senders()
BY_MANIFEST = pytest.mark.parametrize(
    "sender", SENDERS, ids=[sender.manifest for sender in SENDERS]
)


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
    """The scan finds the known restart senders, so the checks below are not empty."""
    assert {sender.manifest for sender in SENDERS} >= {
        "ingestion/deploy/dagster/k8s/dagster-restart.yaml",
        "map/k8s/stac-api-restart.yaml",
    }


@BY_MANIFEST
def test_restart_script_acts_on_its_capture_target(sender: RestartSender) -> None:
    """The failure capture describes a workload that the restart script names."""
    whole_name = rf"(?<![\w-]){re.escape(sender.resource_name)}(?![\w-])"
    assert re.search(whole_name, sender.script)


@BY_MANIFEST
def test_restart_role_grants_every_capture_read(sender: RestartSender) -> None:
    """A failed restart saves its workload's rollout history, Pods, logs, and events."""
    target, history = CONTROLLERS[sender.resource_type]
    needed = {("apps", target, verb) for verb in READ_VERBS}
    needed |= {("apps", history, "list")} | CAPTURE_READS
    assert needed - _granted(sender.role) == set()


@BY_MANIFEST
def test_restart_role_writes_only_by_patching_its_target(sender: RestartSender) -> None:
    """The Role writes only by patching its target kind and holds no wildcard."""
    for rule in sender.role["rules"]:
        assert "*" not in rule["apiGroups"] + rule["resources"] + rule["verbs"]
    writes = {grant for grant in _granted(sender.role) if grant[2] not in READ_VERBS}
    assert writes == {("apps", CONTROLLERS[sender.resource_type][0], "patch")}
