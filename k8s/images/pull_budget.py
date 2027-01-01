"""Give each image a pull budget from its size: the time that a normal pull may take on NRP.

A pull that takes longer stalled or moves too slowly, and another node may do better. Two
parts make the budget:

- ``QUEUE_SECONDS``: the kubelet pulls one image at a time on a node, so a pull can first wait
  for the pulls of other Pods. On December 29 a pull of 32 s of the 20 MB failure runtime
  waited 300 s in all on ``nautilus-it-cpu14.fullerton.edu``.
- The size at ``FLOOR_BYTES_PER_SECOND``. Normal pulls on NRP move 6 to 40 MB/s. The slowest
  pull that finished in the records of December 28 to 31 moved 236 MB in 960 s.

For an image of 180 MB or less, the budget is at most 270 s, the flat budget of December 28.
The deadline contract in ``tests/k8s/failure_logging/test_cronjob_pod_deadlines.py`` gives each
Pod deadline the budgets of its images, and ``k8s.failure_logging.pull_stall_recovery`` evicts
a Pod whose pull runs past its budget.

``k8s/config/image-sizes.json`` holds the compressed size of each image that our tracked files
pin, by repository, and ``python3 -m k8s.images.image_sizes update`` writes it. A new build of
an image keeps the size of its repository until the next update. An image without a size counts
as ``UNKNOWN_IMAGE_BYTES``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import json
import math
from pathlib import Path

QUEUE_SECONDS = 180
FLOOR_BYTES_PER_SECOND = 2_000_000
UNKNOWN_IMAGE_BYTES = 1_000_000_000
SIZES_PATH = Path(__file__).resolve().parents[1] / "config" / "image-sizes.json"
_DOCKER_HUB_PREFIXES = ("docker.io/library/", "docker.io/", "index.docker.io/library/")


def repository(reference: str) -> str:
    """Return the repository of an image reference, in the short form of Docker Hub.

    ``docker.io/library/postgres:16.9@sha256:…`` gives ``postgres``, and
    ``gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-odm@sha256:…`` keeps its host.
    """

    name = reference.split("@", 1)[0]
    head, _, last = name.rpartition("/")
    last = last.split(":", 1)[0]
    name = f"{head}/{last}" if head else last
    for prefix in _DOCKER_HUB_PREFIXES:
        if name.startswith(prefix):
            return name.removeprefix(prefix)
    return name


def load_sizes(path: Path = SIZES_PATH) -> dict[str, int]:
    """Return the compressed size in bytes of each repository in the size file.

    A missing file gives an empty table, so each image counts as ``UNKNOWN_IMAGE_BYTES``.
    """

    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return {str(name): int(size) for name, size in document.get("images", {}).items()}


def image_bytes(reference: str, sizes: Mapping[str, int]) -> int:
    """Return the size of the repository of ``reference``, or ``UNKNOWN_IMAGE_BYTES``."""

    return sizes.get(repository(reference), UNKNOWN_IMAGE_BYTES)


def pull_budget_seconds(size_bytes: int) -> int:
    """Return the seconds that a normal pull of ``size_bytes`` may take, with the queue."""

    return QUEUE_SECONDS + math.ceil(size_bytes / FLOOR_BYTES_PER_SECOND)


def image_pull_budget_seconds(reference: str, sizes: Mapping[str, int]) -> int:
    """Return the pull budget of one image reference."""

    return pull_budget_seconds(image_bytes(reference, sizes))


def pod_pull_budget_seconds(references: Iterable[str], sizes: Mapping[str, int]) -> int:
    """Return the pull budgets of the distinct images of one Pod, added up.

    The kubelet pulls the images of a Pod one after another, so their budgets add up.
    """

    return sum(image_pull_budget_seconds(reference, sizes) for reference in set(references))
