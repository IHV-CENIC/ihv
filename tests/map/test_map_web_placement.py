"""Keep the map web Pods near the West map database and off the unstable core-service nodes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest

ROOT = Path(__file__).parents[2]


def _pod_spec(path: str, name: str) -> dict[str, Any]:
    for document in yaml.safe_load_all((ROOT / path).read_text()):
        if document and document["kind"] == "Deployment":
            if document["metadata"]["name"] == name:
                return document["spec"]["template"]["spec"]
    raise AssertionError(f"{path} has no Deployment {name}")


@pytest.mark.parametrize(
    ("path", "name"),
    [
        # The frontend proxies every API and tile request, so it must sit near the APIs.
        ("map/k8s/map-frontend.yaml", "map-frontend"),
        ("map/k8s/field-capture.yaml", "map-field-capture-api"),
        ("map/k8s/better-auth.yaml", "map-better-auth"),
    ],
)
def test_map_web_pods_prefer_the_west_region_and_skip_core_service_exclusions(
    path: str, name: str
) -> None:
    """The West map primary serves these Pods, and other regions add 40 to 340 ms per hop."""
    affinity = _pod_spec(path, name)["affinity"]["nodeAffinity"]
    assert affinity["preferredDuringSchedulingIgnoredDuringExecution"] == [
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
    (term,) = affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    (expression,) = term["matchExpressions"]
    registry = load_manifest(NODE_MANIFEST)
    assert expression["key"] == "kubernetes.io/hostname"
    assert expression["operator"] == "NotIn"
    assert expression["values"] == registry["profiles"]["core-services"]
    assert "# node-exclusions: core-services" in (ROOT / path).read_text()
    assert path in registry["targets"]
