"""Keep the JupyterHub core Pods on West nodes and off the excluded nodes."""

import json
from pathlib import Path
from typing import Any

import yaml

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


def _excluded_hosts(node_affinity: dict[str, Any]) -> list[str]:
    required = node_affinity["requiredDuringSchedulingIgnoredDuringExecution"]
    terms = required["nodeSelectorTerms"]
    assert len(terms) == 1
    (expression,) = terms[0]["matchExpressions"]
    assert expression["key"] == "kubernetes.io/hostname"
    assert expression["operator"] == "NotIn"
    return expression["values"]


def test_proxy_prefers_west_and_avoids_core_service_exclusions() -> None:
    """The proxy is the public front door, so it follows the core-services placement.

    On December 10 the proxy without a node rule moved across two Missouri nodes and the
    excluded node ucm-fiona01, and the hub lost the proxy API for 31 minutes.
    """
    exclusions = json.loads((ROOT / "k8s/config/cluster-node-exclusions.json").read_text())
    node_affinity = _values()["proxy"]["chp"]["extraPodSpec"]["affinity"]["nodeAffinity"]

    assert node_affinity["preferredDuringSchedulingIgnoredDuringExecution"] == WEST_PREFERENCE
    assert _excluded_hosts(node_affinity) == exclusions["profiles"]["core-services"]


def test_hub_and_proxy_affinity_is_the_only_core_affinity() -> None:
    """The chart writes extraPodSpec after its own core affinity.

    Two affinity keys in one Pod spec do not render, so the chart's node-purpose
    preference must stay off while the hub and the proxy set their own affinity.
    """
    values = _values()

    assert values["scheduling"]["corePods"]["nodeAffinity"]["matchNodePurpose"] == "ignore"
    hub_affinity = values["hub"]["extraPodSpec"]["affinity"]["nodeAffinity"]
    assert hub_affinity["preferredDuringSchedulingIgnoredDuringExecution"] == WEST_PREFERENCE
