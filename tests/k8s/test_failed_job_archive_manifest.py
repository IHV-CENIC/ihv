"""Keep the deployed failed-Job sweeper read-only and limited to one sweep at a time."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from k8s.failure_logging import archive_failed_jobs as archive


def test_sweeper_manifest_grants_only_reads_and_runs_one_sweep_at_a_time() -> None:
    """The deployed sweeper must not be able to change or delete any Kubernetes object."""
    path = Path(__file__).resolve().parents[2] / "k8s/monitoring/failed-job-archive.yaml"
    documents: dict[str, list[dict[str, Any]]] = {}
    for document in yaml.safe_load_all(path.read_text()):
        documents.setdefault(document["kind"], []).append(document)
    (account_object,) = documents["ServiceAccount"]
    account = account_object["metadata"]["name"]
    (cronjob_object,) = documents["CronJob"]
    (container,) = cronjob_object["spec"]["jobTemplate"]["spec"]["template"]["spec"][
        "containers"
    ]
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
    pod = cronjob["jobTemplate"]["spec"]["template"]["spec"]
    assert pod["serviceAccountName"] == account
    (container,) = pod["containers"]
    assert container["command"][:3] == ["python3", "-m", archive.__name__]
