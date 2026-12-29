"""Contracts of the alert rule for a durable owner of our Pods without a registry list."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST, ROOT, load_manifest
from k8s.nodes.coverage_rule import (
    EXCEPTIONS_FILE,
    RULE_FILE,
    covered_owners,
    render_rule,
)
from k8s.nodes.live_drift import consumer_index
from tests.support.prometheus_alert_test_support import promtool_series, replay_alert_rule

CONSUMERS = [
    {"kind": "Deployment", "namespace": "ihv-cenic", "name": "web", "profiles": ["svc"]},
    {"kind": "CronJob", "namespace": "ihv-cenic", "name": "backup", "profiles": ["svc"]},
    {"kind": "postgresql", "namespace": "nrp-thingsboard", "name": "db", "profiles": ["db"]},
    {"kind": "Cluster", "namespace": "ihv-cenic", "name": "pg", "profiles": ["db"]},
    {"kind": "ConfigMap", "namespace": "ihv-cenic", "name": "settings", "profiles": ["svc"]},
]
EXCEPTIONS = {
    "owners": [
        {
            "kind": "Deployment",
            "namespace": "ihv-cenic",
            "names": ["cvat-frontend"],
            "reason": "Waits for our approval.",
        }
    ]
}


def test_the_committed_rule_matches_the_index_and_the_exceptions() -> None:
    """Keep the applied rule in step. `make cluster-nodes-sync` writes it."""
    data = load_manifest(MANIFEST)
    exceptions = json.loads(EXCEPTIONS_FILE.read_text(encoding="utf-8"))

    assert RULE_FILE.read_text(encoding="utf-8") == render_rule(
        consumer_index(data, ROOT)["consumers"], exceptions
    )


def test_indexed_and_excepted_owners_are_covered() -> None:
    """A Zalando cluster covers its StatefulSet. CNPG and ConfigMap consumers own none."""
    assert covered_owners(CONSUMERS, EXCEPTIONS) == {
        ("ihv-cenic", "CronJob"): {"backup"},
        ("ihv-cenic", "Deployment"): {"cvat-frontend", "web"},
        ("nrp-thingsboard", "StatefulSet"): {"db"},
    }


def test_an_exception_that_the_index_names_is_refused() -> None:
    """Make us remove an exception once its owner gets a list."""
    stale = {"owners": [{**EXCEPTIONS["owners"][0], "names": ["web"]}]}

    with pytest.raises(ValueError, match="Deployment ihv-cenic/web has a registry list"):
        covered_owners(CONSUMERS, stale)


@pytest.mark.parametrize(
    "entry",
    [
        pytest.param({"kind": "Job", "names": ["x"], "reason": "r"}, id="kind"),
        pytest.param({"kind": "Deployment", "names": ["x"], "reason": " "}, id="reason"),
        pytest.param({"kind": "Deployment", "names": ["x", "x"], "reason": "r"}, id="twice"),
        pytest.param({"kind": "Deployment", "names": ["web.*"], "reason": "r"}, id="pattern"),
        pytest.param(
            {"kind": "Deployment", "names": ["x"], "reason": "r", "namespace": "other"},
            id="namespace",
        ),
    ],
)
def test_a_malformed_exception_is_refused(entry: dict) -> None:
    """Refuse an unknown kind or namespace, a blank reason, a repeat, or a pattern."""
    """Refuse a malformed exception.

    A Job kind, a blank reason, a name twice, a name pattern, or another namespace fails.
    """
    exceptions = {"owners": [{"namespace": "ihv-cenic", **entry}]}

    with pytest.raises(ValueError):
        covered_owners(CONSUMERS, exceptions)


def _created(kind_label: str, metric: str, namespace: str, name: str) -> dict[str, str]:
    labels = {"namespace": namespace, kind_label: name}
    return {"series": promtool_series(metric, labels), "values": "1767000000+0x90"}


def _alert(kind: str, namespace: str, owner: str) -> dict[str, Any]:
    description = (
        f"{kind} {namespace}/{owner} keeps no registry hostname list, so its Pods can run "
        "on the nodes that broke our workloads. Make its manifest a registry target, or "
        "name it in k8s/config/node-coverage-exceptions.json with the reason."
    )
    return {
        "exp_labels": {
            "alertname": "IHVOwnerWithoutNodeList",
            "kind": kind,
            "namespace": namespace,
            "owner": owner,
            "runbook": "ihv-monitoring",
            "severity": "warning",
            "team": "ihv",
        },
        "exp_annotations": {
            "summary": "IHV workload has no node exclusion list",
            "description": description,
        },
    }


def test_the_rule_alerts_only_for_a_new_owner_after_one_hour(tmp_path: Path) -> None:
    """Fire for each kind of new owner, and stay quiet for indexed and excepted owners."""
    manifest = yaml.safe_load(render_rule(CONSUMERS, EXCEPTIONS))
    (rule,) = manifest["spec"]["groups"][0]["rules"]
    deployment = ("deployment", "kube_deployment_created")
    cronjob = ("cronjob", "kube_cronjob_created")
    statefulset = ("statefulset", "kube_statefulset_created")
    series = [
        # Fires: a new owner of each kind, in each of our namespaces.
        _created(*deployment, "ihv-cenic", "new-app"),
        _created(*cronjob, "ihv-cenic", "new-cron"),
        _created(*statefulset, "nrp-thingsboard", "new-db"),
        _created(*deployment, "ihv-cenic-coder", "coder"),
        # Fires: a name that only starts with the name of an indexed owner.
        _created(*deployment, "ihv-cenic", "web-api"),
        # Quiet: indexed and excepted owners, and an owner in a namespace that is not ours.
        _created(*deployment, "ihv-cenic", "web"),
        _created(*deployment, "ihv-cenic", "cvat-frontend"),
        _created(*cronjob, "ihv-cenic", "backup"),
        _created(*statefulset, "nrp-thingsboard", "db"),
        _created(*deployment, "other-team", "new-app"),
    ]

    replay_alert_rule(tmp_path, rule, series, [], "59m")
    replay_alert_rule(
        tmp_path,
        rule,
        series,
        [
            _alert("CronJob", "ihv-cenic", "new-cron"),
            _alert("Deployment", "ihv-cenic", "new-app"),
            _alert("Deployment", "ihv-cenic", "web-api"),
            _alert("Deployment", "ihv-cenic-coder", "coder"),
            _alert("StatefulSet", "nrp-thingsboard", "new-db"),
        ],
        "61m",
    )
