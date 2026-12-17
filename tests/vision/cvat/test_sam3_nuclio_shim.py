"""Contract tests for the CVAT-compatible SAM3 Nuclio shim."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.support.image_pin_support import assert_pinned, from_images
from tests.support.python_pin_support import (
    image_packages,
    pip_requirements,
    requirement_name,
)
from vision.sam3_shim import backends as sam3_backends
from vision.sam3_shim import cvat
from vision.yolo26_shim import backends as yolo26_backends
from vision.yolo26_shim import cvat as yolo26_cvat


def test_function_document_matches_cvat_lambda_metadata_contract() -> None:
    """Advertise the metadata CVAT's interactor discovery consumes."""
    document = cvat.function_document("pth-facebookresearch-sam3")

    annotations = document["metadata"]["annotations"]
    assert document["metadata"]["name"] == "pth-facebookresearch-sam3"
    assert annotations["type"] == "interactor"
    assert annotations["version"] == "2"
    assert json.loads(annotations["spec"]) == []
    assert annotations["help_message"] == (
        "Click positive and negative points, or draw an optional box, "
        "to segment one object with SAM3. "
        "Enable the label text prompt to find matching instances."
    )
    assert document["status"]["state"] == "ready"


def test_mask_to_cvat_rle_appends_full_image_bounds() -> None:
    """Encode masks in the format the CVAT client consumes."""
    mask = [0, 0, 1, 1, 0, 1]

    assert cvat.mask_to_cvat_rle(mask, width=3, height=2) == [
        2,
        2,
        1,
        1,
        0,
        0,
        2,
        1,
    ]


def test_empty_mask_uses_cvat_empty_mask_sentinel() -> None:
    """Represent empty segmentation responses without malformed RLE."""
    assert cvat.mask_to_cvat_rle([], width=3, height=2) == [0, 0, 0, 0, 0]


def test_shape_from_mask_includes_confidence_attribute() -> None:
    """Preserve prediction confidence when the model exposes one."""
    shape = cvat.shape_from_mask([0, 1, 1, 0], width=2, height=2, confidence=0.875)

    assert shape["type"] == "mask"
    assert shape["attributes"] == [{"spec_id": 0, "value": "0.875000"}]
    assert shape["points"][-4:] == [0, 0, 1, 1]


def test_normalize_first_box_converts_cvat_rectangle_points_to_xyxy() -> None:
    """Accept CVAT's two-corner rectangle payload."""
    assert cvat.normalize_first_box([[10, 20], [4, 8]]) == [4.0, 8.0, 10.0, 20.0]
    assert cvat.normalize_first_box([[10, 20]]) is None


def test_direct_shims_share_normalized_backend_selection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Select model-owned backends through the shared environment factory."""

    monkeypatch.delenv("SAM3_BACKEND", raising=False)
    monkeypatch.delenv("YOLO26_BACKEND", raising=False)
    assert isinstance(sam3_backends.sam3_backend_from_env(), sam3_backends.Sam3TrackerBackend)
    assert isinstance(
        yolo26_backends.yolo26_backend_from_env(),
        yolo26_backends.DisabledBackend,
    )

    monkeypatch.setenv("SAM3_BACKEND", " EMPTY ")
    monkeypatch.setenv("YOLO26_BACKEND", " EMPTY ")
    assert isinstance(sam3_backends.sam3_backend_from_env(), sam3_backends.EmptyBackend)
    assert isinstance(yolo26_backends.yolo26_backend_from_env(), yolo26_backends.EmptyBackend)


def test_direct_shims_keep_model_specific_unknown_backend_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve each shim's exact invalid-selection exception contract."""

    monkeypatch.setenv("SAM3_BACKEND", "NOT-REAL")
    with pytest.raises(RuntimeError, match="^Unknown SAM3_BACKEND value: not-real$"):
        sam3_backends.sam3_backend_from_env()

    monkeypatch.setenv("YOLO26_BACKEND", "NOT-REAL")
    with pytest.raises(ValueError, match="^unknown YOLO26_BACKEND value: not-real$"):
        yolo26_backends.yolo26_backend_from_env()


def test_direct_shims_share_protocol_and_http_owners_in_both_image_contexts() -> None:
    """Keep common CVAT protocol and route mechanics staged into both direct model images."""

    sam3_source = Path(cvat.__file__).read_text(encoding="utf-8")
    yolo26_source = Path(yolo26_cvat.__file__).read_text(encoding="utf-8")
    sam3_backend_source = Path(sam3_backends.__file__).read_text(encoding="utf-8")
    yolo26_backend_source = Path(yolo26_backends.__file__).read_text(encoding="utf-8")
    support = Path("vision/cvat/cvat_shim_support.py").read_text(encoding="utf-8")
    contracts = Path("vision/cvat/cvat_shim_contracts.py").read_text(encoding="utf-8")
    routes = Path("vision/cvat/cvat_shim_routes.py").read_text(encoding="utf-8")
    http = Path("vision/cvat/cvat_shim_http.py").read_text(encoding="utf-8")
    sam3_app = Path("vision/sam3_shim/app.py").read_text(encoding="utf-8")
    yolo26_app = Path("vision/yolo26_shim/app.py").read_text(encoding="utf-8")
    sam3_dockerfile = Path("vision/k8s/Dockerfile.sam3-shim").read_text(encoding="utf-8")
    sam3_packages = image_packages("vision/k8s/Dockerfile.sam3-shim")
    sam3_installs = pip_requirements("vision/k8s/Dockerfile.sam3-shim")
    yolo26_dockerfile = Path("vision/k8s/Dockerfile.cvat-yolo26-shim").read_text(
        encoding="utf-8"
    )

    assert "def mask_to_cvat_rle" not in sam3_source
    assert "def mask_to_cvat_rle" not in yolo26_source
    assert "def dashboard_versions" not in sam3_source
    assert "def dashboard_versions" not in yolo26_source
    assert "def build_cvat_function_document" in support
    assert "def cvat_dashboard_versions" in support
    assert "def mask_to_cvat_rle" in support
    assert "def backend_factory_from_environment" in support
    assert "def backend_from_env" not in sam3_backend_source
    assert "def backend_from_env" not in yolo26_backend_source
    assert "_backend_factory_from_environment(" in sam3_backend_source
    assert "_backend_factory_from_environment(" in yolo26_backend_source
    assert "class CvatDashboardVersionSettings" in contracts
    assert "class CvatShimAppSettings" in contracts
    assert "def register_cvat_api_routes" in routes
    assert "def register_cvat_discovery_routes" not in routes
    assert "def register_cvat_invocation_route" not in routes
    assert "def create_cvat_shim_app" in http
    assert "_routes.register_cvat_api_routes(" in http
    assert "create_cvat_shim_app(" in sam3_app
    assert "create_cvat_shim_app(" in yolo26_app
    assert 'environment_prefix="SAM3_SHIM"' in sam3_app
    assert 'default_label="sam3-shim"' in sam3_app
    assert 'environment_prefix="YOLO26_SHIM"' in yolo26_app
    assert 'default_label="yolo26-shim"' in yolo26_app
    assert '@app.get("/api/versions")' not in sam3_app
    assert '@app.get("/api/versions")' not in yolo26_app
    assert cvat.mask_to_cvat_rle([0, 1, 1, 0], 2, 2) == yolo26_cvat.mask_to_cvat_rle(
        [0, 1, 1, 0], 2, 2
    )
    assert (
        "COPY vision/cvat/cvat_shim_support.py /app/vision/cvat/cvat_shim_support.py"
        in sam3_dockerfile
    )
    assert (
        "COPY vision/cvat/cvat_shim_support.py /app/vision/cvat/cvat_shim_support.py"
        in yolo26_dockerfile
    )
    assert "COPY common/config/__init__.py /app/common/config/__init__.py" in yolo26_dockerfile
    assert "COPY common/io/file_hashes.py /app/common/io/file_hashes.py" in yolo26_dockerfile
    assert (
        "COPY vision/cvat/cvat_shim_contracts.py /app/vision/cvat/cvat_shim_contracts.py"
        in sam3_dockerfile
    )
    assert (
        "COPY vision/cvat/cvat_shim_contracts.py /app/vision/cvat/cvat_shim_contracts.py"
        in yolo26_dockerfile
    )
    assert (
        "COPY vision/cvat/cvat_shim_routes.py /app/vision/cvat/cvat_shim_routes.py"
        in sam3_dockerfile
    )
    assert (
        "COPY vision/cvat/cvat_shim_routes.py /app/vision/cvat/cvat_shim_routes.py"
        in yolo26_dockerfile
    )
    assert (
        "COPY vision/cvat/cvat_shim_http.py /app/vision/cvat/cvat_shim_http.py"
        in sam3_dockerfile
    )
    assert (
        "COPY vision/cvat/cvat_shim_http.py /app/vision/cvat/cvat_shim_http.py"
        in yolo26_dockerfile
    )
    # transformers 5.25.0 and later need huggingface-hub 2 and kernels. Pin both. The model
    # packages come from dev/install/constraints/sam3.txt, which the SAM3 notebook also uses.
    assert {"torch", "torchvision", "kernels", "fastapi", "uvicorn"} <= sam3_packages.keys()
    assert sam3_dockerfile.startswith("FROM ")
    assert_pinned(from_images(sam3_dockerfile)[0][0], "python", r"3\.14\.\d+-slim-trixie")
    assert sam3_dockerfile.count("RUN pip install --no-cache-dir --no-deps") == 5
    # The --no-deps layers install the CUDA wheels of the torch release at exact versions.
    installed = {requirement_name(requirement) for requirement in sam3_installs}
    assert {"nvidia-cublas", "nvidia-cudnn-cu13", "nvidia-nccl-cu13", "cuda-toolkit"} <= (
        installed
    )
    assert "triton" in installed
    assert all("==" in requirement for requirement in sam3_installs), sam3_installs
    # torch 2.15.0 no longer needs nvidia-curand.
    assert "nvidia-curand" not in sam3_dockerfile
    # torch keeps its own layer, at the version in the shim's requirements file.
    assert "RUN grep -x 'torch==.*' /tmp/requirements.txt > /tmp/torch.txt" in sam3_dockerfile
    assert "pip install --no-cache-dir --no-deps -r /tmp/torch.txt" in sam3_dockerfile
    # The shim serves the mirrored model and must not fetch model or kernel code at runtime.
    assert "ENV HF_HUB_OFFLINE=1" in sam3_dockerfile
