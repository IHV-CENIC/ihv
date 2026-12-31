"""Read Kubernetes manifests in tests: their documents, one resource, and a Pod spec.

The module also lists the tracked YAML files, and checks the mount of the published node
exclusion list and the region rule of a Pod that prefers us-west. It parses YAML with the C
loader of libyaml, which reads our manifests about 8 times faster than the Python loader.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from functools import cache
from pathlib import Path, PurePosixPath
import subprocess
from typing import Any, cast

import yaml

from k8s.nodes.cluster_node_exclusions import REGISTRY_PATH_ENV

REPO_ROOT = Path(__file__).resolve().parents[2]
REGION_LABEL = "topology.kubernetes.io/region"
# Literal rules, so a test does not take them from the code that it checks.
NORTH_AMERICA_EXPRESSION = {
    "key": REGION_LABEL,
    "operator": "In",
    "values": ["us-west", "us-mountain", "us-central", "us-east"],
}
WEST_EXPRESSION = {"key": REGION_LABEL, "operator": "In", "values": ["us-west"]}
WEST_PREFERENCE = {"weight": 100, "preference": {"matchExpressions": [WEST_EXPRESSION]}}


def manifest_documents(path: str | Path) -> list[dict[str, Any]]:
    """Return the non-empty YAML documents of one manifest, in file order.

    Args:
        path: Manifest path. A relative path is read from the repository root.

    Returns:
        Each document that is not empty.
    """

    source = Path(path)
    if not source.is_absolute():
        source = REPO_ROOT / source
    return [
        document for document in yaml_documents(source.read_text(encoding="utf-8")) if document
    ]


def yaml_documents(text: str) -> list[Any]:
    """Return each YAML document of a text, as ``yaml.safe_load_all`` does, empty ones too."""
    return list(yaml.load_all(text, Loader=yaml.CSafeLoader))


@cache
def tracked_yaml_files() -> tuple[str, ...]:
    """Return the tracked ``.yaml`` and ``.yml`` files outside ``tmp/``, once per process."""
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "*.yaml", "*.yml", ":!tmp/**"], cwd=REPO_ROOT
    )
    return tuple(name for name in output.decode().split("\0") if name)


def manifest_resource(
    source: str | Path | Iterable[Mapping[str, Any]],
    kind: str,
    name: str | None = None,
) -> dict[str, Any]:
    """Return the one resource of a kind, and of a name when one is given.

    Args:
        source: Manifest path, or documents that a test already loaded.
        kind: Resource kind, such as ``CronJob``.
        name: Optional ``metadata.name``.

    Returns:
        The matching document itself, so a test can change it in place.

    Raises:
        AssertionError: If no resource or more than one resource matches. The message lists
            the kind and name of every document.
    """

    documents = manifest_documents(source) if isinstance(source, (str, Path)) else list(source)
    matches = [
        document
        for document in documents
        if document.get("kind") == kind
        and (name is None or document.get("metadata", {}).get("name") == name)
    ]
    if len(matches) != 1:
        wanted = kind if name is None else f"{kind}/{name}"
        present = ", ".join(
            f"{document.get('kind')}/{document.get('metadata', {}).get('name')}"
            for document in documents
        )
        raise AssertionError(f"Expected one {wanted}, found {len(matches)} in: {present}")
    return cast(dict[str, Any], matches[0])


def pod_spec_of(resource: Mapping[str, Any]) -> dict[str, Any]:
    """Return the Pod spec of a workload.

    A CronJob's Pod spec sits under its job template. A Deployment, StatefulSet, DaemonSet,
    Job, or bare job template keeps it under ``spec.template``. The returned mapping is the
    resource's own object, so a test can change it in place.

    Args:
        resource: Workload resource or job template.

    Returns:
        The Pod spec.

    Raises:
        KeyError: If the resource has no Pod template.
    """

    spec = resource["spec"]
    if "jobTemplate" in spec:
        spec = spec["jobTemplate"]["spec"]
    return spec["template"]["spec"]


def assert_prefers_west_in_north_america(pod: Mapping[str, Any]) -> None:
    """Check that a Pod spec requires a North America region and prefers us-west.

    Each required term holds the North America expression, a preferred term of weight 100
    names us-west, and no node selector names a region.

    Args:
        pod: Pod spec, such as ``pod_spec_of`` returns.

    Raises:
        AssertionError: If a part of the rule is missing.
    """

    assert REGION_LABEL not in pod.get("nodeSelector", {})
    rules = pod["affinity"]["nodeAffinity"]
    terms = rules["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    assert terms
    for term in terms:
        assert NORTH_AMERICA_EXPRESSION in term["matchExpressions"]
        assert WEST_EXPRESSION not in term["matchExpressions"]
    assert WEST_PREFERENCE in rules["preferredDuringSchedulingIgnoredDuringExecution"]


def assert_mounts_published_node_list(
    env: Mapping[str, str | None],
    mounts: Iterable[Mapping[str, Any]],
    claims: Mapping[str, Mapping[str, Any] | None],
) -> None:
    """Check the read-only directory mount for the published node exclusions.

    Args:
        env: The container's environment variables by name.
        mounts: The container's volume mounts, with Kubernetes field names.
        claims: The persistent volume claim source for each Pod volume by name.

    Raises:
        AssertionError: If the variable, mount or claim does not match.
    """

    registry = PurePosixPath(env[REGISTRY_PATH_ENV] or "")
    assert registry == PurePosixPath(
        "/etc/ihv/node-exclusions/cluster-node-exclusions.json.gz"
    )
    (mount,) = [item for item in mounts if item["mountPath"] == str(registry.parent)]
    assert mount.get("subPath") is None
    assert mount.get("subPathExpr") is None
    assert mount.get("readOnly") is True
    assert claims[mount["name"]] == {"claimName": "ihv-node-exclusions", "readOnly": True}
