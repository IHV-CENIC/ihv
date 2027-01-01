"""The pull budget of an image follows its size, and small images keep the budget of 270 s."""

from __future__ import annotations

import json
from pathlib import Path

from k8s.images import pull_budget
from k8s.images.pull_budget import (
    UNKNOWN_IMAGE_BYTES,
    image_pull_budget_seconds,
    load_sizes,
    pod_pull_budget_seconds,
    pull_budget_seconds,
    repository,
)

OURS = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime"


def test_a_reference_gives_its_repository_in_the_short_form_of_docker_hub() -> None:
    """Tags and digests go, and Docker Hub names lose their host and ``library/``."""

    assert repository("docker.io/library/postgres:16.9@sha256:ab") == "postgres"
    assert repository("postgres:16.9") == "postgres"
    assert repository("docker.io/rclone/rclone:1.76.1") == "rclone/rclone"
    assert repository(f"{OURS}@sha256:ab") == OURS
    assert repository("localhost:5000/tools/check:1") == "localhost:5000/tools/check"


def test_a_budget_is_the_queue_wait_and_the_size_at_the_floor_rate() -> None:
    """A 20 MB image gets 190 s, a 180 MB image 270 s, and a 2 GB image 1180 s."""

    assert pull_budget_seconds(20_000_000) == 190
    assert pull_budget_seconds(180_000_000) == 270
    assert pull_budget_seconds(2_000_000_000) == 1180


def test_an_image_without_a_size_counts_as_one_gigabyte() -> None:
    """An unknown repository gets the budget of ``UNKNOWN_IMAGE_BYTES``."""

    assert image_pull_budget_seconds("example.org/unknown:1", {}) == pull_budget_seconds(
        UNKNOWN_IMAGE_BYTES
    )


def test_a_pod_adds_the_budgets_of_its_distinct_images() -> None:
    """The kubelet pulls a Pod's images one after another; a repeated image counts once."""

    sizes = {OURS: 20_000_000, "alpine/k8s": 316_000_000}
    images = [f"{OURS}@sha256:ab", f"{OURS}@sha256:ab", "alpine/k8s:1.36.8@sha256:cd"]

    assert pod_pull_budget_seconds(images, sizes) == 190 + 338


def test_the_size_file_loads_by_repository_and_a_missing_file_is_empty(tmp_path: Path) -> None:
    """``load_sizes`` reads ``images`` and gives no sizes for a missing file."""

    path = tmp_path / "image-sizes.json"
    path.write_text(json.dumps({"description": "x", "images": {"postgres": 160369495}}))

    assert load_sizes(path) == {"postgres": 160369495}
    assert load_sizes(tmp_path / "absent.json") == {}


def test_the_committed_size_file_sizes_the_failure_runtime() -> None:
    """The runtime image reads the committed file, which knows its own image."""

    assert 1_000_000 < load_sizes(pull_budget.SIZES_PATH)[OURS] < 200_000_000
