"""Read Kubernetes manifests in tests: their documents, one resource, and a Pod spec."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, cast

import yaml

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
