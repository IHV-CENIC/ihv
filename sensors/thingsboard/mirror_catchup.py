"""Render the catch-up Job of one hibernated ThingsBoard mirror.

A mirror that slept longer than the primary keeps WAL stops with ``requested WAL segment ...
has already been removed``, and the refresh receipt names that segment as ``missingSegment``.
This Job fetches it and the next segments from the WAL-G archive of the primary into the WAL
folder of the mirror, with ``python3 -m storage.recovery.walg.walg_catchup``. The next refresh
then replays them and streams the rest.

The Job takes the image and the storage settings of the WAL-G receiver, and the placement of
the mirror, because the WAL claim is a block volume in the mirror's region. It mounts only that
claim, which attaches to one node at a time, so the mirror cannot run during the fetch. Apply
it only while the mirror is hibernated, and only with our approval.

Usage: ``python -m sensors.thingsboard.mirror_catchup --region south-east --first SEGMENT``.
Format the output with Prettier before a review.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys
from typing import Any

import yaml

from sensors.thingsboard.regional_postgres import REGIONS
from storage.recovery.walg.walg_catchup import next_segment

ROOT = Path(__file__).parent
RECEIVER = "thingsboard-native-postgres-walg-receiver"
# The WAL-G storage settings of the receiver. The catch-up only reads the archive.
STORAGE_ENV = frozenset(
    {
        "WALG_S3_PREFIX",
        "AWS_ENDPOINT",
        "AWS_REGION",
        "AWS_S3_FORCE_PATH_STYLE",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
    }
)
WAL_MOUNT = "/var/lib/postgresql/wal"
# Each fetch takes about a second, and one run fills at most about 6 GiB, about 400 segments.
DEADLINE_SECONDS = 3600
# NRP wants each limit within 20% of its request.
RESOURCES = {"cpu": "500m", "memory": "256Mi", "ephemeral-storage": "256Mi"}


def catchup_job(
    first: str, mirror: dict[str, Any], receiver: dict[str, Any]
) -> dict[str, Any]:
    """Build the catch-up Job of one mirror.

    Args:
        first: First missing WAL segment, from ``missingSegment`` of the refresh receipt.
        mirror: The CloudNativePG Cluster manifest of the mirror.
        receiver: The Deployment manifest of the WAL-G receiver of the primary.

    Returns:
        A Job manifest in the namespace of the mirror.

    Raises:
        ValueError: ``first`` is not a WAL segment name, or the mirror has not one instance.
    """
    next_segment(first)  # Reject a bad name.
    spec = mirror["spec"]
    if spec["instances"] != 1:
        raise ValueError("a mirror with one instance has one WAL claim to fill")
    cluster = mirror["metadata"]["name"]
    pod = receiver["spec"]["template"]["spec"]
    (container,) = (c for c in pod["containers"] if c["name"] == "wal-receive")
    affinity = spec["affinity"]
    labels = {
        "app.kubernetes.io/name": "thingsboard-mirror-catchup",
        "app.kubernetes.io/part-of": "thingsboard-native",
        "ihv-cenic/mirror": cluster,
    }
    # The block volume attaches over the network, so the Job needs no storage-node toleration.
    placement: dict[str, Any] = {"nodeSelector": deepcopy(affinity["nodeSelector"])}
    if "nodeAffinity" in affinity:  # Only the East mirror carries a hostname list.
        placement["affinity"] = {"nodeAffinity": deepcopy(affinity["nodeAffinity"])}
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": f"{cluster}-catchup-{first[8:].lower()}",
            "namespace": mirror["metadata"]["namespace"],
            "labels": labels,
        },
        "spec": {
            "backoffLimit": 0,
            "activeDeadlineSeconds": DEADLINE_SECONDS,
            "template": {
                "metadata": {"labels": dict(labels)},
                "spec": {
                    "restartPolicy": "Never",
                    "automountServiceAccountToken": False,
                    "imagePullSecrets": deepcopy(pod["imagePullSecrets"]),
                    "securityContext": {
                        "runAsNonRoot": True,
                        "runAsUser": 26,
                        "runAsGroup": 26,
                    },
                    **placement,
                    "containers": [
                        {
                            "name": "catchup",
                            "image": container["image"],
                            "command": [
                                "python3",
                                "-m",
                                "storage.recovery.walg.walg_catchup",
                                "--first",
                                first,
                                "--pg-wal",
                                f"{WAL_MOUNT}/pg_wal",
                            ],
                            "env": [
                                deepcopy(e)
                                for e in container["env"]
                                if e["name"] in STORAGE_ENV
                            ],
                            "securityContext": deepcopy(container["securityContext"]),
                            "resources": {
                                "requests": dict(RESOURCES),
                                "limits": dict(RESOURCES),
                            },
                            "volumeMounts": [
                                {"name": "wal", "mountPath": WAL_MOUNT},
                                {"name": "tmp", "mountPath": "/tmp"},
                            ],
                        }
                    ],
                    "volumes": [
                        {
                            "name": "wal",
                            "persistentVolumeClaim": {"claimName": f"{cluster}-1-wal"},
                        },
                        {"name": "tmp", "emptyDir": {"sizeLimit": "256Mi"}},
                    ],
                },
            },
        },
    }


def _document(path: Path, kind: str, name: str) -> dict[str, Any]:
    for document in yaml.safe_load_all(path.read_text()):
        if document and document["kind"] == kind and document["metadata"]["name"] == name:
            return document
    raise ValueError(f"no {kind} {name} in {path}")


def mirror_cluster(region: str) -> dict[str, Any]:
    """Return the committed CloudNativePG Cluster of the mirror in ``region``."""
    return _document(
        ROOT / "k8s/regional/postgres-replicas.yaml",
        "Cluster",
        f"thingsboard-postgres-{region}",
    )


def receiver_deployment() -> dict[str, Any]:
    """Return the committed Deployment of the WAL-G receiver of the primary."""
    return _document(ROOT / "k8s/native/postgres-walg.yaml", "Deployment", RECEIVER)


def main(argv: list[str] | None = None) -> int:
    """Print the catch-up Job of one mirror from the committed manifests.

    Args:
        argv: Command arguments without the program name.

    Returns:
        0 after the Job is printed.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--region", required=True, choices=REGIONS)
    parser.add_argument("--first", required=True, help="First missing WAL segment name.")
    arguments = parser.parse_args(argv)
    job = catchup_job(arguments.first, mirror_cluster(arguments.region), receiver_deployment())
    print(yaml.safe_dump(job, sort_keys=False), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
