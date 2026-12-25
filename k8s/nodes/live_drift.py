"""Compare the hostname lists of live consumers with the node exclusion registry.

Our manifests hold copies of the registry lists. A copy changes in the cluster only when we
apply its manifest, so a live object can keep an old list. The publisher writes an index of
these consumers beside the registry. The weekly node review reads both, reads each live
object through the Kubernetes API, and reports each list that differs. An old list does not
fail the review. The placement alert of ``k8s.nodes.placement_rule`` finds a Pod that runs on
a node that its current list excludes.

A hostname list is a ``kubernetes.io/hostname`` ``NotIn`` list, or the value of a variable
whose name ends in ``_AVOID_NODES``. The same rules read a manifest and a live object, also
inside the text of a ConfigMap.

The review may read only these consumers. ``make cluster-nodes-sync`` runs the ``roles``
command, which writes the index names into each marked Role rule of the review manifest.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from itertools import permutations
import json
from pathlib import Path
import re
import sys
from typing import Any

from k8s.nodes.cluster_node_exclusions import (
    CSV,
    MANIFEST,
    ROOT,
    TOML,
    VALUES,
    load_manifest,
    read_json,
)

# The kinds that keep a hostname list in the cluster, with the plural of their API path.
PLURALS = {
    "ConfigMap": "configmaps",
    "CronJob": "cronjobs",
    "Deployment": "deployments",
    "StatefulSet": "statefulsets",
    "Cluster": "clusters",
    # The Zalando operator kind of the TimescaleDB clusters.
    "postgresql": "postgresqls",
}
# A Job or a Pod runs once, so its manifest has no lasting live object to compare.
ONE_OFF_KINDS = {"Job", "Pod"}
AVOID_NODES_SUFFIX = "_AVOID_NODES"
# The same lists in the text of a ConfigMap, such as the Dagster instance settings.
TEXT_NOT_IN = re.compile(
    r"key: kubernetes\.io/hostname\s+operator: NotIn\s+values:[^\n]*\n((?:[ \t]*- [^\n]+\n)+)"
)
TEXT_AVOID_NODES = re.compile(r"\b[A-Z0-9_]*_AVOID_NODES=([^\s#]*)")
# A TOML list in ConfigMap text, such as the runner job affinity that Helm renders.
TEXT_TOML_NOT_IN = re.compile(
    r'key = "kubernetes\.io/hostname"\s+operator = "NotIn"\s+values = (\[[^\]\n]*\])'
)
# A file without Kubernetes objects, such as Helm values, names each live object that holds
# its lists, with the profiles of that object's lists.
CONSUMER_MARKER = re.compile(
    r"(?m)^ *# node-consumer: (?P<apiVersion>\S+) (?P<kind>\w+) "
    r"(?P<namespace>[\w-]+)/(?P<name>[\w.-]+) (?P<profiles>[\w,-]+) *$"
)
REVIEW_MANIFEST = ROOT / "k8s/monitoring/cluster-node-review.yaml"
# A Role rule whose names the roles command writes: the consumers of one kind in a namespace.
ROLE_NAMES = re.compile(
    r"(?m)^(?P<indent> *)resourceNames: *# node-consumers: "
    r"(?P<namespace>[\w-]+) (?P<kind>\w+)\n(?:(?P=indent)  - [^\n]+\n)*"
)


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
            for match in TEXT_TOML_NOT_IN.finditer(value):
                # The sync writes each host as a JSON string, which TOML reads the same way.
                found.append(frozenset(json.loads(match.group(1))))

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


def _named_consumers(
    data: dict[str, Any], target: str, text: str
) -> tuple[list[dict[str, Any]], list[str]]:
    """Return the live objects that a file without objects names, and its unchecked profiles.

    Raises:
        ValueError: If a named object has a profile that no list of the file has, or no known
            API path.
    """
    held = {
        found["profile"] for marker in (VALUES, CSV, TOML) for found in marker.finditer(text)
    }
    consumers: list[dict[str, Any]] = []
    covered: set[str] = set()
    for match in CONSUMER_MARKER.finditer(text):
        entry = {key: match[key] for key in ("apiVersion", "kind", "namespace", "name")}
        entry["profiles"] = sorted(match["profiles"].split(","))
        label = f"{target}: {entry['kind']} {entry['namespace']}/{entry['name']}"
        if not set(entry["profiles"]) <= held & set(data["profiles"]):
            raise ValueError(f"{label}: a profile that no list of the file has")
        try:
            resource_path(entry)
        except ValueError as error:
            raise ValueError(f"{label}: {error}") from error
        consumers.append(entry)
        covered.update(entry["profiles"])
    if not consumers:
        return [], [target]
    return consumers, [f"{target}: profile {profile}" for profile in sorted(held - covered)]


def consumer_index(data: dict[str, Any], root: Path) -> dict[str, list[Any]]:
    """Index each object in the registry targets that keeps a hostname list in the cluster.

    Args:
        data: The registry, for its profiles and targets.
        root: The checkout that holds the targets.

    Returns:
        ``consumers``: the API version, kind, namespace, name, and sorted profile names of
        each object. A file without objects, such as Helm values, names its live objects in
        ``# node-consumer:`` comments. ``unchecked``: the one-off Jobs, the files without
        objects that name none, and the profiles of a file that no named object holds.

    Raises:
        ValueError: If a hostname list matches no profile, or an object has no namespace or
            no known API path, or a named object has a profile that its file does not hold.
    """
    import yaml

    # Two profiles with the same hosts give the same list, so either name fits it.
    profile_of: dict[frozenset[str], str] = {}
    for profile in sorted(data["profiles"]):
        profile_of.setdefault(frozenset(data["profiles"][profile]), profile)
    consumers: list[dict[str, Any]] = []
    unchecked: list[str] = []
    for target in data["targets"]:
        text = (root / target).read_text()
        documents = [doc for doc in yaml.safe_load_all(text) if doc]
        if not any(isinstance(doc, dict) and "kind" in doc for doc in documents):
            named, rest = _named_consumers(data, target, text)
            consumers.extend(named)
            unchecked.extend(rest)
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
            # A Job with only a generateName gets a new name at each create, so use the prefix.
            name = metadata.get("name") or f"{metadata.get('generateName')}*"
            label = f"{target}: {resource['kind']} {namespace}/{name}"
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


def render_role_names(text: str, consumers: list[dict[str, Any]]) -> str:
    """Write the names of the consumers of each marked Role rule's namespace and kind.

    Args:
        text: The review manifest.
        consumers: The ``consumers`` of the index.

    Returns:
        The text with each marked name list replaced, and the rest unchanged.

    Raises:
        ValueError: If a marked rule has no consumer. RBAC reads a rule without names as a rule
            for every name.
    """
    names: dict[tuple[str, str], set[str]] = {}
    for entry in consumers:
        names.setdefault((entry["namespace"], entry["kind"]), set()).add(entry["name"])

    def fill(match: re.Match[str]) -> str:
        indent, key = match["indent"], (match["namespace"], match["kind"])
        if key not in names:
            raise ValueError(f"Remove the Role rule without consumers: {' '.join(key)}")
        header = f"{indent}resourceNames: # node-consumers: {' '.join(key)}\n"
        return header + "".join(f"{indent}  - {name}\n" for name in sorted(names[key]))

    return ROLE_NAMES.sub(fill, text)


class UnreadableConsumer(Exception):
    """A live consumer that the report could not read, for a reason other than its absence."""


def _closest_lists(
    expected: list[frozenset[str]], remaining: list[frozenset[str]]
) -> list[frozenset[str] | None]:
    """Give each expected list the live list it shares the most hosts with, in total.

    Each live list goes to at most one expected list. A consumer of our manifests holds at
    most 4 lists, so the search tries each order of the live lists that share a host with an
    expected list. A tie keeps the earlier live list.
    """
    candidates = [live for live in remaining if any(live & want for want in expected)]
    slots: list[frozenset[str] | None] = [*candidates, *[None] * len(expected)]
    best: tuple[int, tuple[frozenset[str] | None, ...]] | None = None
    for order in permutations(slots, len(expected)):
        score = sum(len(want & live) for want, live in zip(expected, order) if live)
        if best is None or score > best[0]:
            best = (score, order)
    assert best is not None
    return [live if live and live & want else None for want, live in zip(expected, best[1])]


def live_drift(
    data: dict[str, Any],
    index: dict[str, list[Any]],
    read: Callable[[dict[str, Any]], dict[str, Any] | None],
) -> dict[str, Any]:
    """Compare each indexed consumer with the registry, and report each list that differs.

    Args:
        data: The published registry. Its profiles give the expected hosts.
        index: The consumer index that the publisher wrote with the registry.
        read: Returns the live object of one index entry, or None when it does not exist. It
            raises ``UnreadableConsumer`` when the read fails for another reason.

    Returns:
        ``drift``: one record for each list that differs, with its profile and the hosts that
        the live list misses or adds. A live list that matches no expected list has the profile
        None. ``stricter``: the same record for each list that keeps every host of its profile
        and adds more. Such a list keeps the object off more nodes than the registry asks, so
        it does not fail the report. ``absent``: each consumer without a live object.
        ``unreadable``: each consumer whose read failed, with the error. ``checked`` and
        ``unchecked`` count and name what the comparison covers.
    """
    drift: list[dict[str, Any]] = []
    stricter: list[dict[str, Any]] = []
    absent: list[str] = []
    unreadable: list[dict[str, str]] = []
    for entry in index["consumers"]:
        identity = {key: entry[key] for key in ("kind", "namespace", "name")}
        consumer = f"{entry['kind']} {entry['namespace']}/{entry['name']}"
        try:
            live = read(entry)
        except UnreadableConsumer as error:
            unreadable.append({"consumer": consumer, "error": str(error)})
            continue
        if live is None:
            absent.append(consumer)
            continue
        remaining = hostname_lists(live)
        unmatched = []
        for profile in entry["profiles"]:
            hosts = frozenset(data["profiles"].get(profile, []))
            if hosts in remaining:
                remaining.remove(hosts)
            else:
                unmatched.append((profile, hosts))
        closest_lists = _closest_lists([hosts for _, hosts in unmatched], remaining)
        for (profile, hosts), match in zip(unmatched, closest_lists):
            closest = match or frozenset()
            if match is not None:
                remaining.remove(match)
            record = identity | {
                "profile": profile,
                "missing_hosts": sorted(hosts - closest),
                "extra_hosts": sorted(closest - hosts),
            }
            if match is not None and not record["missing_hosts"]:
                stricter.append(record)
            else:
                drift.append(record)
        drift.extend(
            identity | {"profile": None, "missing_hosts": [], "extra_hosts": sorted(hosts)}
            for hosts in remaining
        )
    return {
        "checked": len(index["consumers"]),
        "drift": drift,
        "stricter": stricter,
        "absent": absent,
        "unreadable": unreadable,
        "unchecked": index["unchecked"],
    }


def published_paths(registry: Path, consumers: Path) -> tuple[Path, Path]:
    """Pin a mounted pair to one generation when publication races the second open."""

    if (
        registry.parent == consumers.parent
        and registry.is_symlink()
        and registry.readlink() == Path("current") / registry.name
    ):
        directory = (registry.parent / "current").resolve(strict=True)
        return directory / registry.name, directory / consumers.name
    return registry, consumers


def main(argv: list[str] | None = None) -> int:
    """Print the consumer index, write the review Role names, or print the live drift report.

    The report names each drifted list and exits 0 for it, because an old list is a risk only
    while a Pod runs on an excluded node, and the placement alert finds that Pod. The report
    exits 1 when a consumer has no live object, which can mean a stale index: an object that
    we renamed or removed since the last publish. It also exits 1 when a read fails for another
    reason, for example a missing Role rule, after it reads every other consumer.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("index", help="Print the consumer index of our manifests")
    roles = commands.add_parser("roles", help="Write the consumer names into the review Roles")
    roles.add_argument("--check", action="store_true", help="Exit 1 if a name list differs")
    report = commands.add_parser("report", help="Compare the live consumers with the registry")
    report.add_argument("--manifest", type=Path, required=True)
    report.add_argument("--consumers", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "index":
        print(json.dumps(consumer_index(load_manifest(MANIFEST), ROOT), indent=2))
        return 0
    if args.command == "roles":
        text = REVIEW_MANIFEST.read_text()
        index = consumer_index(load_manifest(MANIFEST), ROOT)
        updated = render_role_names(text, index["consumers"])
        if updated != text and not args.check:
            REVIEW_MANIFEST.write_text(updated)
        if updated != text:
            print(REVIEW_MANIFEST.relative_to(ROOT))
        return int(updated != text and args.check)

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
            raise UnreadableConsumer(str(error)) from error
        except OSError as error:
            # URLError and TimeoutError are OSErrors: a network failure on one read.
            raise UnreadableConsumer(f"{type(error).__name__}: {error}") from error
        return live

    manifest, consumers = published_paths(args.manifest, args.consumers)
    result = live_drift(load_manifest(manifest), read_json(consumers), read)
    print(json.dumps(result, indent=2))
    return int(bool(result["absent"] or result["unreadable"]))


if __name__ == "__main__":
    sys.exit(main())
