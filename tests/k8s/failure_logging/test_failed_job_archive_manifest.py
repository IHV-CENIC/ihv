"""Keep the deployed failed-Job sweeper read-only and limited to one sweep at a time."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from k8s.failure_logging import archive_failed_jobs as archive
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


def test_sweeper_manifest_grants_only_reads_and_runs_one_sweep_at_a_time() -> None:
    """The deployed sweeper must not be able to change or delete any Kubernetes object."""
    path = Path(__file__).resolve().parents[3] / "k8s/monitoring/failed-job-archive.yaml"
    documents: dict[str, list[dict[str, Any]]] = {}
    for document in manifest_documents(path):
        documents.setdefault(document["kind"], []).append(document)
    (account_object,) = documents["ServiceAccount"]
    account = account_object["metadata"]["name"]
    (cronjob_object,) = documents["CronJob"]
    (container,) = pod_spec_of(cronjob_object)["containers"]
    command = container["command"]
    swept = [command[i + 1] for i, part in enumerate(command) if part == "--namespace"]
    roles = {role["metadata"]["namespace"]: role for role in documents["Role"]}
    bindings = {
        binding["metadata"]["namespace"]: binding for binding in documents["RoleBinding"]
    }
    # The sweeper reads each namespace that grants it access, and each grant is read-only.
    assert swept == ["ihv-cenic", "nrp-thingsboard"]
    assert set(roles) == set(bindings) == set(swept)
    for namespace in roles:
        rules = roles[namespace]["rules"]
        assert {verb for rule in rules for verb in rule["verbs"]} == {"get", "list"}
        resources = {resource for rule in rules for resource in rule["resources"]}
        assert resources == {"jobs", "pods", "pods/log", "events"}
        assert bindings[namespace]["roleRef"]["name"] == roles[namespace]["metadata"]["name"]
        assert bindings[namespace]["subjects"] == [
            {"kind": "ServiceAccount", "name": account, "namespace": "ihv-cenic"}
        ]
    cronjob = cronjob_object["spec"]
    assert cronjob["concurrencyPolicy"] == "Forbid"
    pod = pod_spec_of(cronjob_object)
    assert pod["serviceAccountName"] == account
    (container,) = pod["containers"]
    assert container["command"][:3] == ["python3", "-m", archive.__name__]


def test_the_retry_time_leaves_the_sweeper_half_of_its_pod_deadline() -> None:
    """An attempt that starts just before the retry time still ends before the deadline."""
    cronjob = manifest_resource("k8s/monitoring/failed-job-archive.yaml", "CronJob")
    job_deadline = cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"]

    assert archive.RETRY_WINDOW_SECONDS * 2 <= pod_spec_of(cronjob)["activeDeadlineSeconds"]
    assert archive.RETRY_WINDOW_SECONDS < job_deadline
