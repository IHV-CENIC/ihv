"""Contracts of the alert rule for our Pods on a node that their own exclusion list names."""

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
    pod: str, node: str, owner_kind: str, owner: str, phase: str = "Running"
) -> list[dict]:
    labels = f'namespace="ihv-cenic", pod="{pod}"'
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
