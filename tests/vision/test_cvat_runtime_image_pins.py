"""Base image and package pin contracts of the CVAT runtime images."""

from __future__ import annotations

import re
from pathlib import Path

from tests.support.image_pin_support import assert_pinned, from_images

GATEWAY_DOCKERFILE = "vision/k8s/Dockerfile.cvat-serverless-gateway"
LAUNCHER_DOCKERFILE = "vision/k8s/Dockerfile.cvat-semantic-launcher"
YOLO26_DOCKERFILE = "vision/k8s/Dockerfile.cvat-yolo26-shim"


def _pinned_install(dockerfile_path: str, requirements_path: str) -> list[str]:
    """Return an image's pins after checking that it installs only exact versions.

    Without --no-deps, pip could add an unpinned package. pip check then proves that the pins
    and the base satisfy every requirement.
    """
    dockerfile = Path(dockerfile_path).read_text(encoding="utf-8")
    install = "pip install --no-cache-dir --no-deps -r /tmp/requirements.txt"
    assert dockerfile.count(install) == 1
    assert any(line.strip().startswith("pip check") for line in dockerfile.splitlines())
    pins = [
        line
        for line in Path(requirements_path).read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    assert all(re.fullmatch(r"[a-z0-9-]+==[0-9][0-9a-z.+]*", line) for line in pins), pins
    return pins


def test_image_adds_pinned_packages_to_the_notebook_base() -> None:
    """Serve models on the base that trains them, and add only pinned packages to it."""
    dockerfile = Path(YOLO26_DOCKERFILE).read_text(encoding="utf-8")
    notebook = Path("notebooks/images/Dockerfile.yolo-jupyterhub").read_text(encoding="utf-8")
    assert dockerfile.splitlines()[0] == notebook.splitlines()[0]
    assert "assert ultralytics.__version__ == '8.4.229'" in dockerfile
    pins = _pinned_install(YOLO26_DOCKERFILE, "vision/yolo26_shim/requirements.txt")
    for pin in (
        "ultralytics==8.4.229",
        "opencv-python==5.1.0.95",
        # PyPI yanked polars 1.43.0. The notebook image already resolves polars 2.2.0.
        "polars==2.2.0",
        "polars-runtime-32==2.2.0",
        "nvidia-ml-py==13.615.71",
        "fastapi==0.165.2",
        "starlette==1.10.0",
        "uvicorn==0.55.0",
        "uvloop==0.23.0",
        # FastAPI 0.165 needs the OpenTelemetry API, and the notebook base does not supply it.
        "opentelemetry-api==1.46.1",
    ):
        assert pin in pins


def test_gateway_runs_exact_pins_on_the_newest_stable_python() -> None:
    """Keep the gateway on Python 3.15, because its compiled packages ship 3.15 wheels."""
    dockerfile = Path(GATEWAY_DOCKERFILE).read_text(encoding="utf-8")
    assert dockerfile.startswith("FROM ")
    assert_pinned(from_images(dockerfile)[0][0], "python", r"3\.15\.\d+-slim-trixie")
    pins = _pinned_install(GATEWAY_DOCKERFILE, "vision/serverless_gateway/requirements.txt")
    for pin in ("fastapi==0.165.2", "starlette==1.10.0", "uvicorn==0.55.0", "uvloop==0.23.0"):
        assert pin in pins


def test_launcher_runs_exact_pins_on_the_gateway_python_base() -> None:
    """Run the launcher on the gateway base, because all its packages ship 3.15 wheels."""
    dockerfile = Path(LAUNCHER_DOCKERFILE).read_text(encoding="utf-8")
    gateway = Path(GATEWAY_DOCKERFILE).read_text(encoding="utf-8")
    assert dockerfile.splitlines()[0] == gateway.splitlines()[0]
    # The media Jobs decode and encode video with the ffmpeg package of the base release.
    assert "apt-get install -y --no-install-recommends ffmpeg ca-certificates" in dockerfile
    # test_cvat_version_alignment owns the cvat-cli version, which must match the server.
    pins = _pinned_install(LAUNCHER_DOCKERFILE, "vision/semantic_launcher/requirements.txt")
    for pin in (
        "fastapi==0.165.2",
        "uvicorn==0.55.0",
        "kubernetes==37.0.3",
        "boto3==1.44.19",
        "numpy==2.5.5",
        "zstandard==0.26.0",
        "pillow==13.0.0",
    ):
        assert pin in pins
