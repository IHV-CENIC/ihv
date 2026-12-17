"""Compare the hostname lists of live consumers with the node exclusion registry.

Our manifests hold copies of the registry lists. A copy changes in the cluster only when we
apply its manifest, so a live object can keep an old list. The publisher writes an index of
these consumers beside the registry. The weekly node review reads both, reads each live
object through the Kubernetes API, and reports each list that differs.

A hostname list is a ``kubernetes.io/hostname`` ``NotIn`` list, or the value of a variable
whose name ends in ``_AVOID_NODES``. The same rules read a manifest and a live object, also
inside the text of a ConfigMap.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
import json
from pathlib import Path
import re
import sys
from typing import Any

from k8s.nodes.cluster_node_exclusions import MANIFEST, ROOT, load_manifest, read_json

# The kinds that keep a hostname list in the cluster, with the plural of their API path.
PLURALS = {
    "ConfigMap": "configmaps",
    "CronJob": "cronjobs",
    "Deployment": "deployments",
    "StatefulSet": "statefulsets",
    "Cluster": "clusters",
}
# A Job or a Pod runs once, so its manifest has no lasting live object to compare.
ONE_OFF_KINDS = {"Job", "Pod"}
AVOID_NODES_SUFFIX = "_AVOID_NODES"
# The same lists in the text of a ConfigMap, such as the Dagster instance settings.
TEXT_NOT_IN = re.compile(
    r"key: kubernetes\.io/hostname\s+operator: NotIn\s+values:[^\n]*\n((?:[ \t]*- [^\n]+\n)+)"
)
TEXT_AVOID_NODES = re.compile(r"\b[A-Z0-9_]*_AVOID_NODES=([^\s#]*)")


def _hosts(csv: str) -> frozenset[str]:
    return frozenset(item.strip() for item in csv.split(",") if item.strip())


def hostname_lists(resource: dict[str, Any]) -> list[frozenset[str]]:
    """Return each hostname list of one manifest or live object, in document order.

    An empty ``_AVOID_NODES`` value holds no list. Host order inside a list does not count.
    The object's own metadata and status do not count: ``kubectl apply`` keeps a copy of the
    applied object in an annotation.
    """
    found: list[frozenset[str]] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if (
                value.get("key") == "kubernetes.io/hostname"
                and value.get("operator") == "NotIn"
            ):
                found.append(frozenset(value.get("values") or []))
                return
            name, setting = value.get("name"), value.get("value")
            if isinstance(name, str) and name.endswith(AVOID_NODES_SUFFIX):
                if isinstance(setting, str) and _hosts(setting):
                    found.append(_hosts(setting))
                return
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str):
            for match in TEXT_NOT_IN.finditer(value):
                lines = match.group(1).splitlines()
                found.append(frozenset(line.split("- ", 1)[1].strip() for line in lines))
            for match in TEXT_AVOID_NODES.finditer(value):
                if _hosts(match.group(1)):
                    found.append(_hosts(match.group(1)))

    walk({key: value for key, value in resource.items() if key not in {"metadata", "status"}})
    return found


def resource_path(entry: dict[str, Any]) -> str:
    """Return the Kubernetes API path that reads one indexed consumer.

    Raises:
        ValueError: If the kind has no known API path.
    """
    plural = PLURALS.get(entry["kind"])
    if plural is None:
        raise ValueError(f"No read-only API path for kind {entry['kind']}")
    group = "/api/v1" if entry["apiVersion"] == "v1" else f"/apis/{entry['apiVersion']}"
    return f"{group}/namespaces/{entry['namespace']}/{plural}/{entry['name']}"


def consumer_index(data: dict[str, Any], root: Path) -> dict[str, list[Any]]:
    """Index each object in the registry targets that keeps a hostname list in the cluster.

    Args:
        data: The registry, for its profiles and targets.
        root: The checkout that holds the targets.

    Returns:
        ``consumers``: the API version, kind, namespace, name, and sorted profile names of
        each object. ``unchecked``: the targets and one-off Jobs that no lasting live object
        holds, such as Helm values.

    Raises:
        ValueError: If a hostname list matches no profile, or an object has no namespace or
            no known API path.
    """
    import yaml

    # Two profiles with the same hosts give the same list, so either name fits it.
    profile_of: dict[frozenset[str], str] = {}
    for profile in sorted(data["profiles"]):
        profile_of.setdefault(frozenset(data["profiles"][profile]), profile)
    consumers: list[dict[str, Any]] = []
    unchecked: list[str] = []
    for target in data["targets"]:
        documents = [doc for doc in yaml.safe_load_all((root / target).read_text()) if doc]
        if not any(isinstance(doc, dict) and "kind" in doc for doc in documents):
            unchecked.append(target)
            continue
        resources = [
            item
            for doc in documents
            for item in (doc.get("items", []) if doc.get("kind") == "List" else [doc])
        ]
        for resource in resources:
            lists = hostname_lists(resource)
            if not lists:
                continue
            metadata = resource.get("metadata", {})
            namespace = metadata.get("namespace")
            label = f"{target}: {resource['kind']} {namespace}/{metadata.get('name')}"
            if resource["kind"] in ONE_OFF_KINDS:
                unchecked.append(label)
                continue
            if not namespace:
                raise ValueError(f"{label}: a consumer needs a namespace")
            profiles = []
            for hosts in lists:
                if hosts not in profile_of:
                    raise ValueError(
                        f"{label}: a hostname list matches no profile: {sorted(hosts)}"
                    )
                profiles.append(profile_of[hosts])
            entry = {
                "apiVersion": resource["apiVersion"],
                "kind": resource["kind"],
                "namespace": namespace,
                "name": metadata["name"],
                "profiles": sorted(profiles),
            }
            try:
                resource_path(entry)
            except ValueError as error:
                raise ValueError(f"{label}: {error}") from error
            consumers.append(entry)
    return {"consumers": consumers, "unchecked": unchecked}


def live_drift(
    data: dict[str, Any],
    index: dict[str, list[Any]],
    read: Callable[[dict[str, Any]], dict[str, Any] | None],
) -> dict[str, Any]:
    """Compare each indexed consumer with the registry, and report each list that differs.

    Args:
        data: The published registry. Its profiles give the expected hosts.
        index: The consumer index that the publisher wrote with the registry.
        read: Returns the live object of one index entry, or None when it does not exist.

    Returns:
        ``drift``: one record for each list that differs, with its profile and the hosts that
        the live list misses or adds. A live list that matches no expected list has the profile
        None. ``absent``: each consumer without a live object. ``checked`` and ``unchecked``
        count and name what the comparison covers.
    """
    drift: list[dict[str, Any]] = []
    absent: list[str] = []
    for entry in index["consumers"]:
        identity = {key: entry[key] for key in ("kind", "namespace", "name")}
        live = read(entry)
        if live is None:
            absent.append(f"{entry['kind']} {entry['namespace']}/{entry['name']}")
            continue
        remaining = hostname_lists(live)
        unmatched = []
        for profile in entry["profiles"]:
            hosts = frozenset(data["profiles"].get(profile, []))
            if hosts in remaining:
                remaining.remove(hosts)
            else:
                unmatched.append((profile, hosts))
        for profile, hosts in unmatched:
            overlapping = [live_hosts for live_hosts in remaining if live_hosts & hosts]
            closest = max(
                overlapping, key=lambda live_hosts: len(live_hosts & hosts), default=None
            )
            if closest is None:
                closest = frozenset()
            else:
                remaining.remove(closest)
            drift.append(
                identity
                | {
                    "profile": profile,
                    "missing_hosts": sorted(hosts - closest),
                    "extra_hosts": sorted(closest - hosts),
                }
            )
        drift.extend(
            identity | {"profile": None, "missing_hosts": [], "extra_hosts": sorted(hosts)}
            for hosts in remaining
        )
    return {
        "checked": len(index["consumers"]),
        "drift": drift,
        "absent": absent,
        "unchecked": index["unchecked"],
    }


def main(argv: list[str] | None = None) -> int:
    """Print the consumer index, or the live drift report.

    The report exits 1 on drift, and also when a consumer has no live object. That can mean a
    stale index: an object that we renamed or removed since the last publish.

    Raises:
        KubernetesApiError: If the API refuses a read for a reason other than a missing
            object, for example a missing Role rule.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("index", help="Print the consumer index of our manifests")
    report = commands.add_parser("report", help="Compare the live consumers with the registry")
    report.add_argument("--manifest", type=Path, required=True)
    report.add_argument("--consumers", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "index":
        print(json.dumps(consumer_index(load_manifest(MANIFEST), ROOT), indent=2))
        return 0

    from k8s.runtime.k8s_service_account import (
        KubernetesApiError,
        KubernetesServiceAccountClient,
    )

    client = KubernetesServiceAccountClient.from_environment()

    def read(entry: dict[str, Any]) -> dict[str, Any] | None:
        try:
            live: dict[str, Any] = client.request(resource_path(entry))
        except KubernetesApiError as error:
            if error.status_code == 404:
                return None
            raise
        return live

    result = live_drift(load_manifest(args.manifest), read_json(args.consumers), read)
    print(json.dumps(result, indent=2))
    return int(bool(result["drift"] or result["absent"]))


if __name__ == "__main__":
    sys.exit(main())
