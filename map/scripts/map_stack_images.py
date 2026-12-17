"""Check the image pins of the map stack and the Deployments that run them.

Each map stack manifest names its images by digest, as our December 16 option A requires.
``map/scripts/deploy_map_stack.sh`` calls this module twice:

- ``check`` runs before any cluster change. Each container and init container image in the
  stack manifests must name a sha256 digest. Each group in :data:`SHARED_IMAGES` must name one
  image, because a migration or schema check gates the containers in its group.
- ``verify`` runs after the rollouts. Each Deployment in :data:`DEPLOYMENTS` must still run the
  image that its manifest names. The scaled-to-zero STT and media worker are in the list, so a
  release also updates their templates.

``python3 -m dev.tools.image_pins update NEW --from OLD`` moves a digest in every manifest
that names it, so one update keeps each group on one image.

Usage:
    python -m map.scripts.map_stack_images check
    python -m map.scripts.map_stack_images verify --namespace ihv-cenic

Exit behavior: 0 when every rule holds. 2 when ``check`` finds an image without a digest or a
split group. 1 when ``verify`` finds a Deployment on another image, or when kubectl or a
manifest lookup fails.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
import re
import sys
from typing import Any

import yaml

from common.io import kubectl

ROOT = Path(__file__).resolve().parents[2]
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")


def _documents(path: Path) -> list[dict[str, Any]]:
    """Return the non-empty YAML documents of one manifest."""
    with path.open(encoding="utf-8") as stream:
        return [document for document in yaml.safe_load_all(stream) if document]


def _containers(document: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield the init containers and containers of a workload document, if it has a Pod."""
    template = document.get("spec", {}).get("template")
    if template is not None:
        yield from template["spec"].get("initContainers", [])
        yield from template["spec"].get("containers", [])


@dataclass(frozen=True)
class Container:
    """One container of one workload in a stack manifest.

    Attributes:
        manifest: Repository-relative manifest path.
        workload: The workload name, or the ``generateName`` of a Job template.
        name: The container or init container name.
    """

    manifest: str
    workload: str
    name: str

    def image(self, root: Path = ROOT) -> str:
        """Return the image that the manifest names for this container.

        Args:
            root: Repository root that holds :attr:`manifest`.

        Returns:
            The image reference, as the manifest writes it.

        Raises:
            LookupError: If the manifest has no such workload or container.
        """
        for document in _documents(root / self.manifest):
            metadata = document.get("metadata", {})
            if self.workload in (metadata.get("name"), metadata.get("generateName")):
                for item in _containers(document):
                    if item["name"] == self.name:
                        return str(item["image"])
        raise LookupError(f"{self.manifest} has no container {self.name} in {self.workload}")


_STT = "map/k8s/field-capture-stt.yaml"
_SENSOR = "ingestion/deploy/sensors/k8s/sensor-ingestion.yaml"
API = Container("map/k8s/field-capture.yaml", "map-field-capture-api", "api")
WORKER = Container(_STT, "map-field-capture-media-worker", "worker")
SENSOR_API = Container(_SENSOR, "map-sensor-ingestion", "api")
AUTH = Container("map/k8s/better-auth.yaml", "map-better-auth", "auth")

DEPLOYMENTS = (
    Container("map/k8s/map-frontend.yaml", "map-frontend", "nginx"),
    AUTH,
    API,
    Container(_STT, "map-field-capture-stt", "stt"),
    WORKER,
    SENSOR_API,
)
"""Each stack Deployment and the container whose live image must match its manifest."""

SHARED_IMAGES = (
    (
        API,
        WORKER,
        Container(
            "map/k8s/field-capture-schema-migration.yaml",
            "map-field-capture-schema-",
            "migrate",
        ),
    ),
    (
        SENSOR_API,
        Container(_SENSOR, "map-sensor-ingestion", "check-schema"),
        Container(
            "ingestion/deploy/sensors/k8s/sensor-schema-migration.yaml",
            "map-sensor-schema-",
            "migrate",
        ),
    ),
    (AUTH, Container(AUTH.manifest, AUTH.workload, "migrate")),
)
"""Containers that must name one image, because a migration or schema check gates them."""

MANIFESTS = tuple(
    sorted(
        {item.manifest for item in DEPLOYMENTS}
        | {member.manifest for group in SHARED_IMAGES for member in group}
    )
)
"""Every stack manifest that ``check`` reads."""


def check(root: Path = ROOT) -> list[str]:
    """Return each problem with the image pins of the stack manifests.

    Args:
        root: Repository root that holds :data:`MANIFESTS`.

    Returns:
        One message per image without a digest and per group that names more than one image.
        An empty list means the manifests can be applied.
    """
    problems = []
    for manifest in MANIFESTS:
        for document in _documents(root / manifest):
            for item in _containers(document):
                if not DIGEST.search(str(item["image"])):
                    problems.append(
                        f"{manifest}: {item['name']} must name a sha256 digest, not a tag: "
                        f"{item['image']}"
                    )
    for group in SHARED_IMAGES:
        images = sorted({member.image(root) for member in group})
        if len(images) > 1:
            members = ", ".join(f"{member.workload}/{member.name}" for member in group)
            problems.append(f"{members} must name one image: {', '.join(images)}")
    return problems


def live_image(namespace: str) -> Callable[[Container], str]:
    """Return a reader of the image that one Deployment container runs.

    Args:
        namespace: Namespace of the stack Deployments.

    Returns:
        A function that reads one Deployment with kubectl and returns the image of the named
        container. It returns an empty string when the Deployment has no such container.
    """

    def read(container: Container) -> str:
        deployment = kubectl.run_json(
            "get",
            "deployment",
            container.workload,
            "-o",
            "json",
            namespace=namespace,
            request_timeout=15,
            timeout=30,
        )
        for item in _containers(deployment):
            if item["name"] == container.name:
                return str(item["image"])
        return ""

    return read


def drift(live: Callable[[Container], str], root: Path = ROOT) -> list[str]:
    """Return each stack Deployment whose live image differs from its manifest.

    Args:
        live: Returns the image that a Deployment container runs.
        root: Repository root that holds the manifests.

    Returns:
        One message per Deployment in :data:`DEPLOYMENTS` that runs another image.
    """
    problems = []
    for container in DEPLOYMENTS:
        deployed = live(container)
        if deployed != container.image(root):
            problems.append(
                f"{container.workload} did not retain the image digest of its manifest: "
                f"{deployed}"
            )
    return problems


def main(argv: list[str] | None = None) -> int:
    """Run ``check`` or ``verify`` and print each problem to standard error.

    Args:
        argv: Command arguments without the program name. ``None`` reads ``sys.argv``.

    Returns:
        The exit status: 0, or 2 for ``check`` problems, or 1 for ``verify`` problems.
    """
    parser = argparse.ArgumentParser(description="Check the map stack image pins.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="check the manifests before any cluster change")
    verify = commands.add_parser(
        "verify", help="compare the live Deployments with the manifests"
    )
    verify.add_argument("--namespace", required=True)
    args = parser.parse_args(argv)
    if args.command == "check":
        problems, failure = check(), 2
    else:
        problems, failure = drift(live_image(args.namespace)), 1
    for problem in problems:
        print(problem, file=sys.stderr)
    return failure if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
