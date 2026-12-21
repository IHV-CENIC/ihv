"""Contracts for the staged YOLO26 CVAT detector and gateway integration."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from vision.cvat.scripts import write_yolo26_cvat_provenance as provenance_writer
from vision.cvat.serverless_gateway.registry import discover
from vision.cvat.yolo26_shim import backends, cvat

from common.io import file_hashes
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)
from tests.support.shell_script_test_support import write_executable


def test_semantic_detector_advertises_only_reviewable_vineyard_labels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CVAT should see semantic regions as a detector, never instance truth."""
    monkeypatch.setenv("YOLO26_MODEL_KIND", "semantic")
    document = cvat.function_document("pth-ultralytics-yolo26m-sem-vineyard-v2-trial")
    annotations = document["metadata"]["annotations"]

    assert annotations["type"] == "detector"
    assert annotations["model_role"] == "semantic"
    assert json.loads(annotations["spec"]) == [
        {"name": "canopy", "type": "mask"},
        {"name": "sky", "type": "mask"},
        {"name": "dirt", "type": "mask"},
        {"name": "ground_cover", "type": "mask"},
        {"name": "pole", "type": "mask"},
        {"name": "fence_post", "type": "mask"},
        {"name": "trunk", "type": "mask"},
        {"name": "pipe", "type": "mask"},
        {"name": "cluster", "type": "mask"},
        {"name": "human", "type": "mask"},
        {"name": "vehicle", "type": "mask"},
    ]
    assert "not instance truth" in document["spec"]["description"]


def test_instance_detector_uses_a_separate_operational_label_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prevent semantic scene classes from leaking into unattended instance output."""
    monkeypatch.setenv("YOLO26_MODEL_KIND", "instance")
    assert cvat.labels_for_kind() == (
        "vine",
        "trunk",
        "grape_cluster",
        "trellis_post",
        "disease_region",
    )
    annotation = cvat.annotation_from_mask("vine", [0, 1, 1, 0], width=2, height=2)
    assert annotation == {
        "label": "vine",
        "type": "mask",
        "mask": [0, 1, 1, 0, 0, 0, 1, 1],
    }


def test_detector_mask_is_cropped_bitmap_for_cvat_converter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CVAT converts detector bitmaps to RLE; returning RLE here corrupts the saved mask."""
    from cvat_sdk.masks import decode_mask
    from vision.cvat.cvat_shim import mask_to_cvat_rle

    monkeypatch.setenv("YOLO26_MODEL_KIND", "semantic")
    expected = [0, 0, 0, 0, 1, 0, 0, 0, 0]
    raw = cvat.annotation_from_mask("canopy", expected, width=3, height=3)["mask"]
    assert raw == [1, 1, 1, 1, 1]
    # Match CVAT lambda_manager's bitmap-to-RLE step, then read stored pixels back.
    *pixels, left, top, right, bottom = raw
    rle = mask_to_cvat_rle(pixels, right - left + 1, bottom - top + 1)
    stored = rle[:-4] + [left, top, right, bottom]
    assert decode_mask(stored, image_width=3, image_height=3).reshape(-1).tolist() == [
        bool(value) for value in expected
    ]


def test_gateway_discovers_separate_ready_shims_and_routes_by_function_name() -> None:
    """One CVAT endpoint can expose SAM3 and parked-model services independently."""

    class FakeUpstream:
        def __init__(self, name: str) -> None:
            self.name = name

        def functions(self) -> dict[str, dict[str, str]]:
            return {self.name: {"metadata": {"name": self.name}}}

        def invoke(self, function: str, payload: dict[str, str]) -> list[dict[str, str]]:
            return [{"function": function, "image": payload["image"]}]

    sam3 = FakeUpstream("pth-facebookresearch-sam3")
    yolo = FakeUpstream("pth-ultralytics-yolo26m-sem-vineyard-v2-trial")
    discovered = discover((sam3, yolo))

    assert list(discovered) == [sam3.name, yolo.name]
    routed_upstream, _ = discovered[yolo.name]
    assert routed_upstream.invoke(yolo.name, {"image": "encoded"}) == [
        {"function": yolo.name, "image": "encoded"}
    ]


def test_cvat_yolo26_manifests_stage_models_but_do_not_claim_gpu_capacity() -> None:
    """Model deployments stay parked until reviewed weights and provenance exist."""
    manifest = Path("vision/cvat/k8s/cvat-yolo26-shims.yaml")
    documents = manifest_documents(manifest)
    resources = {
        (document["kind"], document["metadata"]["name"]): document for document in documents
    }
    for name, prefix, role in (
        ("cvat-yolo26-sem-shim", "_cvat/models/yolo26m-sem-vineyard-v2-trial", "semantic"),
        ("cvat-yolo26-seg-shim", "_cvat/models/yolo26m-seg-vineyard", "instance"),
    ):
        deployment = resources[("Deployment", name)]
        init = pod_spec_of(deployment)["initContainers"][0]
        runtime = pod_spec_of(deployment)["containers"][0]
        env = {item["name"]: item["value"] for item in runtime["env"]}
        init_env = {item["name"]: item["value"] for item in init["env"]}

        assert deployment["spec"]["replicas"] == 0
        assert init_env["YOLO26_S3_PREFIX"] == prefix
        assert env["YOLO26_MODEL_KIND"] == role
        assert runtime["resources"]["limits"]["nvidia.com/gpu"] == "1"


def test_gateway_and_build_path_keep_yolo_models_out_of_the_sam3_process() -> None:
    """The active SAM3 service remains independent from staged detector services."""
    gateway_manifest = Path("vision/cvat/k8s/cvat-serverless-gateway.yaml")
    gateway_document = gateway_manifest.read_text(encoding="utf-8").split("---", 1)[1]
    gateway = yaml.safe_load(gateway_document)
    env = {
        item["name"]: item["value"] for item in pod_spec_of(gateway)["containers"][0]["env"]
    }
    build_script = Path("vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )
    gateway_dockerfile = Path("vision/cvat/k8s/Dockerfile.cvat-serverless-gateway").read_text(
        encoding="utf-8"
    )

    assert env["CVAT_SERVERLESS_UPSTREAMS"].split(",") == [
        "http://cvat-sam3-shim:8070",
        "http://cvat-yolo26-sem-shim:8070",
        "http://cvat-yolo26-seg-shim:8070",
    ]
    assert env["CVAT_UPSTREAM_TIMEOUT_SECONDS"] == "120"
    assert 'echo "Unknown CVAT_COMPONENT: ${CVAT_COMPONENT}"' in build_script
    from k8s.images.native_image_catalog import load_native_image_catalog

    images = {(entry.family, entry.component): entry for entry in load_native_image_catalog()}
    assert images[("cvat", "yolo26")].name == "cvat-yolo26-shim"
    assert images[("cvat", "gateway")].name == "cvat-serverless-gateway"
    assert ("cvat", "semantic-launcher") in images

    def sources(component: str) -> set[str]:
        source_list = images[("cvat", component)].sources_file
        assert source_list is not None
        return set(Path(source_list).read_text(encoding="utf-8").splitlines())

    shim_modules = {"vision/cvat/cvat_shim.py", "vision/cvat/cvat_shim_routes.py"}
    assert {
        "vision/cvat/yolo26_shim/",
        "common/config/__init__.py",
        "common/io/file_hashes.py",
        *shim_modules,
    } <= sources("yolo26")
    assert {"vision/sam3_shim/", *shim_modules} <= sources("sam3")
    # The gateway only routes requests, so it carries the route table and no shim runtime.
    assert sources("gateway") == {
        "vision/cvat/serverless_gateway/",
        "vision/cvat/cvat_shim_routes.py",
    }
    assert (
        "COPY vision/cvat/cvat_shim_routes.py /app/vision/cvat/cvat_shim_routes.py"
        in gateway_dockerfile
    )
    assert 'k8s_image_build_publish "${root}"' in build_script


def test_detector_activation_requires_a_ready_service_and_gateway_discovery() -> None:
    """Keep the live detector transition explicit instead of auto-scaling unchecked weights."""
    script = Path("vision/cvat/scripts/activate_cvat_yolo26_model.sh").read_text(
        encoding="utf-8"
    )

    assert "usage: $0 {semantic|instance}" in script
    assert 'scale deployment/"${DEPLOYMENT}" --replicas=1' in script
    assert 'rollout status deployment/"${DEPLOYMENT}" --timeout=15m' in script
    assert "http://cvat-serverless-gateway:8070/api/functions" in script


def test_provenance_sidecar_binds_checkpoint_digest_to_the_instance_contract(
    tmp_path: Path,
) -> None:
    """The S3 sidecar prevents a detector from silently using different weights."""
    checkpoint = tmp_path / "best.pt"
    checkpoint.write_bytes(b"reviewed-yolo26-instance-checkpoint")

    metadata = provenance_writer.provenance(
        checkpoint,
        "instance",
        "runs/vineyard/instance-v1",
    )

    assert metadata["model_family"] == "YOLO26"
    assert metadata["model_role"] == "instance"
    assert metadata["checkpoint"] == "best.pt"
    assert metadata["labels"] == [
        "vine",
        "trunk",
        "grape_cluster",
        "trellis_post",
        "disease_region",
    ]
    assert metadata["checkpoint_sha256"] == (
        "f2e832f9ba1d2ddbad3c355c8ff47733e5af9574238f3ea646e8acdf8bc478a9"
    )


@pytest.mark.parametrize(
    ("written_role", "replace_weights", "message"),
    [
        ("semantic", False, "role does not match this detector service"),
        ("instance", True, "does not match its provenance digest"),
    ],
)
def test_backend_checks_the_record_and_digest_before_it_loads_the_weights(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    written_role: str,
    replace_weights: bool,
    message: str,
) -> None:
    """Refuse a mismatched record or changed weights before Ultralytics reads them."""
    monkeypatch.setenv("YOLO26_MODEL_KIND", "instance")
    monkeypatch.setenv("YOLO26_MODEL_DIR", str(tmp_path))
    checkpoint = tmp_path / "best.pt"
    checkpoint.write_bytes(b"reviewed-yolo26-checkpoint")
    record = provenance_writer.provenance(checkpoint, written_role, None)
    (tmp_path / "model.json").write_text(json.dumps(record), encoding="utf-8")
    if replace_weights:
        checkpoint.write_bytes(b"other-weights")
    # A None entry makes ``import ultralytics`` fail, so reaching it fails the test.
    monkeypatch.setitem(sys.modules, "ultralytics", None)

    with pytest.raises(ValueError, match=message):
        backends.UltralyticsBackend()._load()


def test_checkpoint_digest_uses_the_repository_file_hash_owner(tmp_path: Path) -> None:
    """Keep sidecar creation and detector validation on the shared digest implementation."""

    checkpoint = tmp_path / "best.pt"
    checkpoint.write_bytes(b"reviewed-yolo26-instance-checkpoint")

    assert file_hashes.sha256_file(checkpoint) == (
        "f2e832f9ba1d2ddbad3c355c8ff47733e5af9574238f3ea646e8acdf8bc478a9"
    )
    assert provenance_writer._sha256_file is file_hashes.sha256_file
    assert backends._sha256_file is file_hashes.sha256_file
    assert "sha256" not in provenance_writer.__dict__
    assert "_sha256" not in backends.__dict__
    assert file_hashes.__all__ == ["sha256_file"]
    assert not Path(backends.__file__).with_name("model_artifacts.py").exists()


@pytest.mark.parametrize("kind", ["semantic", "instance"])
def test_predict_uses_the_ultralytics_defaults(
    monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Pass no head, IoU, detection count, or mask size, so the Ultralytics defaults apply.

    The default full-size masks give instance polygons in frame coordinates. Only an instance
    request sets the score threshold.
    """
    monkeypatch.setenv("YOLO26_MODEL_KIND", kind)
    calls = []

    class Model:
        def predict(self, **kwargs):
            calls.append(kwargs)
            return ["result"]

    backend = backends.UltralyticsBackend()
    backend._loaded = True
    backend._model = Model()
    monkeypatch.setattr(backends, "_decode_image", lambda payload: "image")
    monkeypatch.setattr(backend, "_semantic_annotations", lambda result: [])
    monkeypatch.setattr(backend, "_instance_annotations", lambda result: [])

    backend.invoke({"image": "encoded", "threshold": 0.4})

    (args,) = calls
    expected = {"source": "image", "device": backend.device, "verbose": False}
    if kind == "instance":
        expected["conf"] = 0.4
    assert args == expected


def _model_sync_script(deployment: str, model_dir: Path) -> str:
    """Return a shim Deployment's model-sync script, writing to ``model_dir``."""
    manifest = manifest_resource(
        Path("vision/cvat/k8s/cvat-yolo26-shims.yaml"), "Deployment", deployment
    )
    (init,) = pod_spec_of(manifest)["initContainers"]
    assert init["command"] == ["sh", "-ceu"]
    return init["args"][0].replace("/models/yolo26", str(model_dir))


@pytest.mark.parametrize("deployment", ["cvat-yolo26-sem-shim", "cvat-yolo26-seg-shim"])
@pytest.mark.parametrize("staged", [(), ("best.pt",), ("best.pt", "model.json")])
def test_model_sync_names_a_missing_model_file(
    tmp_path: Path, deployment: str, staged: tuple[str, ...]
) -> None:
    """A shim with no staged model must say which file the S3 prefix lacks.

    On December 7 the instance shim's init container exited 1 with an empty log, because its
    prefix held no model and the file checks fail without a message.
    """
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir()
    # The stub stands in for a sync that copies only the staged files.
    write_executable(
        stub_dir / "aws",
        "#!/bin/sh\n" + "".join(f'printf x > "{model_dir / name}"\n' for name in staged),
    )
    result = subprocess.run(
        ["sh", "-ceu", _model_sync_script(deployment, model_dir)],
        capture_output=True,
        text=True,
        env={
            "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}",
            "YOLO26_S3_BUCKET": "ihv-cenic",
            "YOLO26_S3_PREFIX": "_cvat/models/example",
        },
        check=False,
    )

    if staged == ("best.pt", "model.json"):
        assert (result.returncode, result.stderr) == (0, "")
        return
    missing = next(name for name in ("best.pt", "model.json") if name not in staged)
    assert result.returncode == 1
    assert result.stderr == (
        f"Missing {model_dir / missing} after syncing s3://ihv-cenic/_cvat/models/example/\n"
    )
