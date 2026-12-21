"""Images that must run one package version take it from one constraints file."""

from __future__ import annotations

import pytest
from k8s.images.native_image_catalog import load_native_image_catalog

from tests.support.python_pin_support import CONSTRAINTS, REPO_ROOT, file_pins, image_packages

# Each constraints file and the two images that install it. The first image of each pair is the
# notebook where we train or explore. The second serves or runs the same work.
PAIRS = {
    "dev/install/constraints/influxdb.txt": (
        "notebooks/images/Dockerfile.sensor-jupyterhub",
        "sensors/influxdb/runtime/Dockerfile.python",
    ),
    "dev/install/constraints/sam3.txt": (
        "notebooks/images/Dockerfile.sam3-jupyterhub",
        "vision/k8s/Dockerfile.sam3-shim",
    ),
    "dev/install/constraints/yolo.txt": (
        "notebooks/images/Dockerfile.yolo-jupyterhub",
        "vision/cvat/k8s/Dockerfile.cvat-yolo26-shim",
    ),
}


def test_each_constraints_file_names_its_images() -> None:
    """A new constraints file needs its pair here, so the rules below check it."""
    found = sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for path in (REPO_ROOT / CONSTRAINTS).glob("*.txt")
    )

    assert found == sorted(PAIRS)


@pytest.mark.parametrize("constraints", sorted(PAIRS))
def test_paired_images_install_each_shared_version_from_the_constraints_file(
    constraints: str,
) -> None:
    """Both images stage the file, install with it, and pin no shared package themselves."""
    shared = file_pins(constraints)
    sources = {entry.dockerfile: entry.sources_file for entry in load_native_image_catalog()}

    assert shared and all(shared.values())
    for dockerfile in PAIRS[constraints]:
        listed = (REPO_ROOT / str(sources[dockerfile])).read_text(encoding="utf-8")
        packages = image_packages(dockerfile)

        assert constraints in listed.splitlines(), dockerfile
        assert {name: packages.get(name) for name in shared} == shared, dockerfile
