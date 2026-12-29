"""Contracts of the alert rules for our Pods on an excluded node or on a reserved node."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST, ROOT, load_manifest
from k8s.nodes.live_drift import consumer_index
from k8s.nodes.placement_rule import RULE_FILE, placement_selectors, render_rule

REGISTRY = {"profiles": {"svc": ["bad.example.org"], "db": ["slow.example.org"]}}
CODER = "ihv-cenic-coder"
CONSUMERS = [
    {"kind": "Deployment", "namespace": "ihv-cenic", "name": "web", "profiles": ["svc"]},
    {"kind": "CronJob", "namespace": "ihv-cenic", "name": "backup", "profiles": ["svc"]},
    {"kind": "Cluster", "namespace": "ihv-cenic", "name": "db", "profiles": ["db", "svc"]},
    {"kind": "ConfigMap", "namespace": "ihv-cenic", "name": "settings", "profiles": ["svc"]},
]


def test_the_committed_rule_matches_the_registry_and_its_consumers() -> None:
    """Keep the applied rule in step with the registry. `make cluster-nodes-sync` writes it."""
    data = load_manifest(MANIFEST)

    assert RULE_FILE.read_text(encoding="utf-8") == render_rule(
        data, consumer_index(data, ROOT)["consumers"]
    )


def test_a_consumer_without_an_owner_is_named_as_uncovered() -> None:
    """Name a ConfigMap consumer in the header, because no Pod names it as its owner."""
    _, uncovered = placement_selectors(REGISTRY, CONSUMERS)

    assert uncovered == ["ConfigMap ihv-cenic/settings"]
    assert "#   ConfigMap ihv-cenic/settings\n" in render_rule(REGISTRY, CONSUMERS)


def test_a_name_that_is_not_a_dns_name_is_refused() -> None:
    """Refuse a name with regular expression characters, which would match other Pods."""
    consumers = [
        {"kind": "Deployment", "namespace": "ihv-cenic", "name": "web.*", "profiles": ["svc"]}
    ]

    with pytest.raises(ValueError, match="Not a DNS name"):
        placement_selectors(REGISTRY, consumers)


def _pod(
    pod: str,
    node: str,
    owner_kind: str,
    owner: str,
    phase: str = "Running",
    namespace: str = "ihv-cenic",
) -> list[dict]:
    labels = f'namespace="{namespace}", pod="{pod}"'
    info = (
        f'{labels}, node="{node}", created_by_kind="{owner_kind}", created_by_name="{owner}"'
    )
    series = [{"series": f"kube_pod_info{{{info}}}", "values": "1+0x40"}]
    for name in ("Running", "Succeeded"):
        value = "1+0x40" if name == phase else "0+0x40"
        series.append(
            {"series": f'kube_pod_status_phase{{{labels}, phase="{name}"}}', "values": value}
        )
    return series


def test_the_rule_alerts_only_for_a_running_pod_on_a_node_of_its_owner_profile(
    tmp_path: Path,
) -> None:
    """Fire after 15 min for each owner kind, and stay quiet for each near miss."""
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for the placement rule replay"
    manifest = yaml.safe_load(render_rule(REGISTRY, CONSUMERS))
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": manifest["spec"]["groups"]}))
    series = [
        # Fires: each owner kind on a host of its profile.
        *_pod("web-7d9c8f6b5-x2k4q", "bad.example.org", "ReplicaSet", "web-7d9c8f6b5"),
        *_pod("backup-29963820-abcde", "bad.example.org", "Job", "backup-29963820"),
        *_pod("db-1", "slow.example.org", "Cluster", "db"),
        # Quiet: a good node, another Deployment whose name starts with web, a Job made by
        # hand, a finished Pod, and a host of a profile that the owner does not use.
        *_pod("web-7d9c8f6b5-good1", "good.example.org", "ReplicaSet", "web-7d9c8f6b5"),
        *_pod("web-api-5f6d7c8b9-q1w2e", "bad.example.org", "ReplicaSet", "web-api-5f6d7c8b9"),
        *_pod("backup-initial-zxcvb", "bad.example.org", "Job", "backup-initial"),
        *_pod(
            "backup-29963805-fghij", "bad.example.org", "Job", "backup-29963805", "Succeeded"
        ),
        *_pod("web-7d9c8f6b5-slow1", "slow.example.org", "ReplicaSet", "web-7d9c8f6b5"),
    ]

    def alert(pod: str, node: str, profile: str) -> dict:
        return {
            "exp_labels": {
                "alertname": "IHVPodOnExcludedNode",
                "namespace": "ihv-cenic",
                "pod": pod,
                "node": node,
                "profile": profile,
                "runbook": "ihv-monitoring",
                "severity": "warning",
                "team": "ihv",
            }
        }

    firing = [
        alert("backup-29963820-abcde", "bad.example.org", "svc"),
        alert("db-1", "slow.example.org", "db"),
        alert("web-7d9c8f6b5-x2k4q", "bad.example.org", "svc"),
    ]
    test = {
        "interval": "1m",
        "input_series": series,
        "alert_rule_test": [
            {"eval_time": "14m", "alertname": "IHVPodOnExcludedNode", "exp_alerts": []},
            {
                "eval_time": "16m",
                "alertname": "IHVPodOnExcludedNode",
                "exp_alerts": [
                    {**item, "exp_annotations": _annotations(item["exp_labels"])}
                    for item in firing
                ],
            },
        ],
    }
    replay = tmp_path / "replay.yaml"
    replay.write_text(yaml.safe_dump({"rule_files": [str(rules)], "tests": [test]}))
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stdout + result.stderr


def _annotations(labels: dict[str, str]) -> dict[str, str]:
    return {
        "summary": "IHV Pod runs on an excluded node",
        "description": (
            f"ihv-cenic/{labels['pod']} runs on {labels['node']}, which its "
            f"{labels['profile']} node exclusion list names. Restart its workload, which "
            "applies the current list, or delete the Pod."
        ),
    }


def _taint(node: str, key: str, value: str) -> dict:
    labels = f'node="{node}", key="{key}", value="{value}", effect="NoSchedule"'
    return {"series": f"kube_node_spec_taint{{{labels}}}", "values": "1+0x40"}


def test_the_reserved_rule_alerts_for_a_running_pod_of_ours_on_a_reserved_node(
    tmp_path: Path,
) -> None:
    """Fire after 15 min in each namespace of ours, and stay quiet for each near miss."""
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for the placement rule replay"
    manifest = yaml.safe_load(render_rule(REGISTRY, CONSUMERS))
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": manifest["spec"]["groups"]}))
    series = [
        _taint("osdf-1.example.org", "nautilus.io/reservation", "osdf"),
        _taint("system-1.example.org", "nautilus.io/system", "perfsonar"),
        # Fires: a Pod of ours on a reserved node, in ihv-cenic and in the coder namespace.
        *_pod("web-7d9c8f6b5-r1s2v", "osdf-1.example.org", "ReplicaSet", "web-7d9c8f6b5"),
        *_pod("coder-ws-0", "osdf-1.example.org", "StatefulSet", "coder-ws", namespace=CODER),
        # Quiet: a node with another taint, a node without a taint, a finished Pod, and a
        # Pod of another namespace.
        *_pod("web-7d9c8f6b5-s3t4u", "system-1.example.org", "ReplicaSet", "web-7d9c8f6b5"),
        *_pod("web-7d9c8f6b5-good2", "good.example.org", "ReplicaSet", "web-7d9c8f6b5"),
        *_pod(
            "backup-29963805-klmno",
            "osdf-1.example.org",
            "Job",
            "backup-29963805",
            "Succeeded",
        ),
        *_pod("other-0", "osdf-1.example.org", "StatefulSet", "other", namespace="osdf"),
    ]

    def alert(namespace: str, pod: str) -> dict:
        labels = {
            "alertname": "IHVPodOnReservedNode",
            "namespace": namespace,
            "pod": pod,
            "node": "osdf-1.example.org",
            "reservation": "osdf",
            "runbook": "ihv-monitoring",
            "severity": "warning",
            "team": "ihv",
        }
        description = (
            f"{namespace}/{pod} runs on osdf-1.example.org, which NRP reserves for the osdf "
            "group. Remove the toleration of nautilus.io/reservation from its workload, which "
            "restarts it on another node."
        )
        return {
            "exp_labels": labels,
            "exp_annotations": {
                "summary": "IHV Pod runs on a reserved node",
                "description": description,
            },
        }

    test = {
        "interval": "1m",
        "input_series": series,
        "alert_rule_test": [
            {"eval_time": "14m", "alertname": "IHVPodOnReservedNode", "exp_alerts": []},
            {
                "eval_time": "16m",
                "alertname": "IHVPodOnReservedNode",
                "exp_alerts": [
                    alert(CODER, "coder-ws-0"),
                    alert("ihv-cenic", "web-7d9c8f6b5-r1s2v"),
                ],
            },
        ],
    }
    replay = tmp_path / "replay.yaml"
    replay.write_text(yaml.safe_dump({"rule_files": [str(rules)], "tests": [test]}))
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stdout + result.stderr
