"""Base image and package pin contracts of the CVAT runtime images."""

from __future__ import annotations

import re
from pathlib import Path

from tests.support.image_pin_support import assert_pinned, from_images
from tests.support.python_pin_support import image_packages, pip_packages

GATEWAY_DOCKERFILE = "vision/cvat/k8s/Dockerfile.cvat-serverless-gateway"
LAUNCHER_DOCKERFILE = "vision/cvat/k8s/Dockerfile.cvat-semantic-launcher"
YOLO26_DOCKERFILE = "vision/cvat/k8s/Dockerfile.cvat-yolo26-shim"


def _pinned_install(dockerfile_path: str) -> dict[str, str]:
    """Return an image's packages after checking that it installs only exact versions.

    Without --no-deps, pip could add an unpinned package. pip check then proves that the pins
    and the base satisfy every requirement. A copied constraints file can set a version.
    """
    dockerfile = Path(dockerfile_path).read_text(encoding="utf-8")
    install = "pip install --no-cache-dir --no-deps -r /tmp/requirements.txt"
    assert dockerfile.count(install) == 1
    assert any(line.strip().startswith("pip check") for line in dockerfile.splitlines())
    packages = image_packages(dockerfile_path)
    exact = [re.fullmatch(r"[0-9][0-9a-z.+]*", version) for version in packages.values()]
    assert all(exact), packages
    return packages


def test_image_adds_pinned_packages_to_the_notebook_base() -> None:
    """Serve models on the base that trains them, and add only pinned packages to it."""
    dockerfile = Path(YOLO26_DOCKERFILE).read_text(encoding="utf-8")
    notebook = Path("notebooks/images/Dockerfile.yolo-jupyterhub").read_text(encoding="utf-8")
    assert dockerfile.splitlines()[0] == notebook.splitlines()[0]
    # tests/dev/test_python_pin_constraints.py checks ultralytics and OpenCV with the notebook.
    packages = _pinned_install(YOLO26_DOCKERFILE)
    # FastAPI needs the OpenTelemetry API, and the notebook base does not supply it.
    assert {
        "polars",
        "polars-runtime-32",
        "nvidia-ml-py",
        "fastapi",
        "starlette",
        "uvicorn",
        "uvloop",
        "opentelemetry-api",
    } <= packages.keys()
    # PyPI yanked polars 1.43.0. The polars runtime wheel must match the polars release.
    assert packages["polars-runtime-32"] == packages["polars"]


def test_gateway_runs_exact_pins_on_the_newest_stable_python() -> None:
    """Keep the gateway on Python 3.15, because its compiled packages ship 3.15 wheels."""
    dockerfile = Path(GATEWAY_DOCKERFILE).read_text(encoding="utf-8")
    assert dockerfile.startswith("FROM ")
    assert_pinned(from_images(dockerfile)[0][0], "python", r"3\.15\.\d+-slim-trixie")
    packages = _pinned_install(GATEWAY_DOCKERFILE)
    assert {"fastapi", "starlette", "uvicorn", "uvloop"} <= packages.keys()


def test_launcher_runs_exact_pins_on_the_gateway_python_base() -> None:
    """Run the launcher on the gateway base, because all its packages ship 3.15 wheels."""
    dockerfile = Path(LAUNCHER_DOCKERFILE).read_text(encoding="utf-8")
    gateway = Path(GATEWAY_DOCKERFILE).read_text(encoding="utf-8")
    assert dockerfile.splitlines()[0] == gateway.splitlines()[0]
    # The media Jobs decode and encode video with the ffmpeg package of the base release.
    assert "apt-get install -y --no-install-recommends ffmpeg ca-certificates" in dockerfile
    # test_cvat_version_alignment owns the cvat-cli version, which must match the server.
    packages = _pinned_install(LAUNCHER_DOCKERFILE)
    assert {
        "fastapi",
        "uvicorn",
        "kubernetes",
        "boto3",
        "numpy",
        "zstandard",
        "pillow",
    } <= packages.keys()
    # The GPU Jobs write zstd masks that the launcher reads, so both install one version.
    job_packages = pip_packages("vision/cvat/semantic_launcher/jobs.py")
    assert job_packages["zstandard"] == f"zstandard=={packages['zstandard']}"
