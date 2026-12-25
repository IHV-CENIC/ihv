"""Return the JSON Patch that sets a live workload's hostname lists to the current registry.

A running workload keeps the hostname lists that it started with. Our restart CronJobs restart
some workloads every day or two. When a restart sends these operations in the same patch as
its restart annotation, or while the workload has no Pods, the workload takes the current
lists without another rollout.

The Pod mounts the ``ihv-node-exclusions`` claim read-only at ``/registry``. The publisher
switches the registry and consumer index together in that namespace. The index names the
profiles of each object. Each list goes to the profile it matches or overlaps most, as in the
live drift report. Each replace follows a test of the current value, so the API server
refuses the patch when a list changed after we read it.

Usage: kubectl get deployment NAME -o json | python3 -m k8s.nodes.current_exclusions
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any

from k8s.nodes.cluster_node_exclusions import REGISTRY_PATH_ENV, read_json
from k8s.nodes.live_drift import AVOID_NODES_SUFFIX, live_drift, published_paths

REGISTRY = Path("/registry/cluster-node-exclusions.json.gz")
CONSUMERS = Path("/registry/cluster-node-consumers.json.gz")
CONSUMERS_PATH_ENV = "IHV_NODE_CONSUMERS_PATH"


def _pointer(parts: list[str | int]) -> str:
    return "".join("/" + str(part).replace("~", "~0").replace("/", "~1") for part in parts)


def _hosts(csv: str) -> frozenset[str]:
    return frozenset(item.strip() for item in csv.split(",") if item.strip())


def _targets(
    live: dict[str, Any], data: dict[str, Any], entry: dict[str, Any]
) -> dict[frozenset[str], list[str]]:
    """Map the hosts of each live list that differs from its profile to the profile's list."""
    report = live_drift(data, {"consumers": [entry], "unchecked": []}, lambda _: live)
    targets: dict[frozenset[str], list[str]] = {}
    for record in report["drift"] + report["stricter"]:
        if record["profile"] is None:
            continue
        want = data["profiles"][record["profile"]]
        hosts = (frozenset(want) - set(record["missing_hosts"])) | set(record["extra_hosts"])
        targets[hosts] = list(want)
    return targets


def current_list_ops(
    live: dict[str, Any], data: dict[str, Any], consumers: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Return test and replace operations for each hostname list that differs from its profile.

    Args:
        live: The live object, as the API server returns it.
        data: The published registry.
        consumers: The ``consumers`` of the published index.

    Returns:
        A test and a replace operation for each ``kubernetes.io/hostname`` ``NotIn`` list and
        each ``*_AVOID_NODES`` value that differs from its profile. An empty list when the
        object is not a consumer, or when its lists are current.
    """
    identity = (live["kind"], live["metadata"]["namespace"], live["metadata"]["name"])
    entries = [e for e in consumers if (e["kind"], e["namespace"], e["name"]) == identity]
    if not entries:
        return []
    targets = _targets(live, data, entries[0])
    ops: list[dict[str, Any]] = []

    def walk(value: Any, path: list[str | int]) -> None:
        if isinstance(value, dict):
            if (
                value.get("key") == "kubernetes.io/hostname"
                and value.get("operator") == "NotIn"
            ):
                hosts = frozenset(value.get("values") or [])
                if hosts in targets:
                    where = _pointer([*path, "values"])
                    ops.append({"op": "test", "path": where, "value": value["values"]})
                    ops.append({"op": "replace", "path": where, "value": targets[hosts]})
                return
            name, setting = value.get("name"), value.get("value")
            if isinstance(name, str) and name.endswith(AVOID_NODES_SUFFIX):
                if isinstance(setting, str) and _hosts(setting) in targets:
                    where = _pointer([*path, "value"])
                    current = ",".join(targets[_hosts(setting)])
                    ops.append({"op": "test", "path": where, "value": setting})
                    ops.append({"op": "replace", "path": where, "value": current})
                return
            for key, item in value.items():
                if not path and key in {"metadata", "status"}:
                    continue
                walk(item, [*path, key])
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, [*path, index])

    walk(live, [])
    return ops


def main(argv: list[str] | None = None) -> int:
    """Read one live object on standard input and print its operations as a JSON array."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry", type=Path, default=Path(os.environ.get(REGISTRY_PATH_ENV) or REGISTRY)
    )
    parser.add_argument(
        "--consumers", type=Path, default=Path(os.environ.get(CONSUMERS_PATH_ENV) or CONSUMERS)
    )
    args = parser.parse_args(argv)
    live = json.load(sys.stdin)
    registry, consumers = published_paths(args.registry, args.consumers)
    ops = current_list_ops(live, read_json(registry), read_json(consumers)["consumers"])
    name = f"{live['kind']} {live['metadata']['namespace']}/{live['metadata']['name']}"
    print(f"{name}: {len(ops) // 2} hostname lists set to the registry", file=sys.stderr)
    print(json.dumps(ops))
    return 0


if __name__ == "__main__":
    sys.exit(main())
