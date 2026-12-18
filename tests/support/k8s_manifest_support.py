"""Read Kubernetes manifests in tests: their documents, one resource, and a Pod spec.

The module also checks the mount of the published node exclusion list.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any, cast

import yaml

from k8s.nodes.cluster_node_exclusions import REGISTRY_PATH_ENV

REPO_ROOT = Path(__file__).resolve().parents[2]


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
        document
        for document in yaml.safe_load_all(source.read_text(encoding="utf-8"))
        if document
    ]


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


def assert_mounts_published_node_list(
    env: Mapping[str, str | None],
    mounts: Iterable[Mapping[str, Any]],
    configmaps: Mapping[str, Mapping[str, Any] | None],
) -> None:
    """Check that a container reads the node exclusion list from its ConfigMap mount.

    ``IHV_NODE_EXCLUSIONS_PATH`` names the gzip list in the folder that ConfigMap
    ``ihv-node-exclusions`` fills. The mount is read-only and has no subPath, so kubelet
    replaces the file after each publish, and the next placement reads the new list.

    Args:
        env: The container's environment variables by name.
        mounts: The container's volume mounts, with Kubernetes field names.
        configmaps: The ConfigMap source of each Pod volume by volume name, or None.

    Raises:
        AssertionError: If the variable, the mount, or the volume does not match.
    """

    registry = PurePosixPath(env[REGISTRY_PATH_ENV] or "")
    assert registry.name == "cluster-node-exclusions.json.gz", registry
    (mount,) = [item for item in mounts if item["mountPath"] == str(registry.parent)]
    assert mount.get("subPath") is None
    assert mount.get("readOnly") is True
    assert (configmaps[mount["name"]] or {}).get("name") == "ihv-node-exclusions"
