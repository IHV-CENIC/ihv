"""Keep the JupyterHub core Pods in North America, prefer West, and avoid excluded nodes."""

import json
from pathlib import Path
from typing import Any

import yaml

from tests.support.k8s_manifest_support import NORTH_AMERICA_EXPRESSION

ROOT = Path(__file__).resolve().parents[2]
WEST_PREFERENCE = [
    {
        "weight": 100,
        "preference": {
            "matchExpressions": [
                {
                    "key": "topology.kubernetes.io/region",
                    "operator": "In",
                    "values": ["us-west"],
                }
            ]
        },
    }
]


def _values() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "notebooks/k8s/config.yaml").read_text())


def _profiles() -> dict[str, list[str]]:
    registry = json.loads((ROOT / "k8s/config/cluster-node-exclusions.json").read_text())
    return registry["profiles"]


def _excluded_host_lists(node_affinity: dict[str, Any]) -> list[list[str]]:
    """Return the NotIn host list of each hostname expression in the one required term.

    The term also requires a North America region, so the West preference cannot start the
    Pod overseas.
    """
    required = node_affinity["requiredDuringSchedulingIgnoredDuringExecution"]
    terms = required["nodeSelectorTerms"]
    assert len(terms) == 1
    assert NORTH_AMERICA_EXPRESSION in terms[0]["matchExpressions"]
    expressions = [e for e in terms[0]["matchExpressions"] if e != NORTH_AMERICA_EXPRESSION]
    assert all(e["key"] == "kubernetes.io/hostname" for e in expressions)
    assert all(e["operator"] == "NotIn" for e in expressions)
    return [e["values"] for e in expressions]


def test_proxy_prefers_west_and_avoids_core_service_exclusions() -> None:
    """The proxy is the public front door, so it follows the core-services placement.

    On December 10 the proxy without a node rule moved across two Missouri nodes and the
    excluded node ucm-fiona01, and the hub lost the proxy API for 31 minutes.
    """
    node_affinity = _values()["proxy"]["chp"]["extraPodSpec"]["affinity"]["nodeAffinity"]

    assert node_affinity["preferredDuringSchedulingIgnoredDuringExecution"] == WEST_PREFERENCE
    assert _excluded_host_lists(node_affinity) == [_profiles()["core-services"]]


def test_hub_and_proxy_affinity_is_the_only_core_affinity() -> None:
    """The chart writes extraPodSpec after its own core affinity.

    Two affinity keys in one Pod spec do not render, so the chart's node-purpose
    preference must stay off while the hub and the proxy set their own affinity.
    """
    values = _values()

    assert values["scheduling"]["corePods"]["nodeAffinity"]["matchNodePurpose"] == "ignore"
    hub_affinity = values["hub"]["extraPodSpec"]["affinity"]["nodeAffinity"]
    assert hub_affinity["preferredDuringSchedulingIgnoredDuringExecution"] == WEST_PREFERENCE


def test_hub_avoids_its_own_and_core_service_exclusions() -> None:
    """The hub keeps its own hold and also avoids the core-services nodes.

    On December 11 the redeployed hub landed on k8s-chase-ci-07, which booted 26 times in
    the seven days before. The core-services profile already excluded that node.
    """
    profiles = _profiles()
    node_affinity = _values()["hub"]["extraPodSpec"]["affinity"]["nodeAffinity"]

    assert _excluded_host_lists(node_affinity) == [
        profiles["jupyterhub-hub"],
        profiles["core-services"],
    ]
