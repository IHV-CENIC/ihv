"""Contracts for the staged YOLO26 CVAT detector and gateway integration."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess

import pytest
import yaml

from common.io import file_hashes
from yolo.serverless_gateway.registry import discover
from yolo.scripts import write_yolo26_cvat_provenance as provenance_writer
from yolo.yolo26_shim import backends, cvat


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

    from yolo.cvat.cvat_shim_support import mask_to_cvat_rle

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
    manifest = Path("yolo/k8s/cvat-yolo26-shims.yaml")
    documents = yaml.safe_load_all(manifest.read_text(encoding="utf-8"))
    resources = {
        (document["kind"], document["metadata"]["name"]): document
        for document in documents
        if document is not None
    }
    for name, prefix, role in (
        ("cvat-yolo26-sem-shim", "_cvat/models/yolo26m-sem-vineyard-v2-trial", "semantic"),
        ("cvat-yolo26-seg-shim", "_cvat/models/yolo26m-seg-vineyard", "instance"),
    ):
        deployment = resources[("Deployment", name)]
        init = deployment["spec"]["template"]["spec"]["initContainers"][0]
        runtime = deployment["spec"]["template"]["spec"]["containers"][0]
        env = {item["name"]: item["value"] for item in runtime["env"]}
        init_env = {item["name"]: item["value"] for item in init["env"]}

        assert deployment["spec"]["replicas"] == 0
        assert init_env["YOLO26_S3_PREFIX"] == prefix
        assert env["YOLO26_MODEL_KIND"] == role
        assert runtime["resources"]["limits"]["nvidia.com/gpu"] == "1"


def test_gateway_and_build_path_keep_yolo_models_out_of_the_sam3_process() -> None:
    """The active SAM3 service remains independent from staged detector services."""
    gateway_manifest = Path("yolo/k8s/cvat-serverless-gateway.yaml")
    gateway_document = gateway_manifest.read_text(encoding="utf-8").split("---", 1)[1]
    gateway = yaml.safe_load(gateway_document)
    env = {
        item["name"]: item["value"]
        for item in gateway["spec"]["template"]["spec"]["containers"][0]["env"]
    }
    build_script = Path("yolo/scripts/build_cvat_runtime_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )
    gateway_dockerfile = Path("yolo/k8s/Dockerfile.cvat-serverless-gateway").read_text(
        encoding="utf-8"
    )

    assert env["CVAT_SERVERLESS_UPSTREAMS"].split(",") == [
        "http://cvat-sam3-shim:8070",
        "http://cvat-yolo26-sem-shim:8070",
        "http://cvat-yolo26-seg-shim:8070",
    ]
    assert env["CVAT_UPSTREAM_TIMEOUT_SECONDS"] == "120"
    assert 'echo "Unknown CVAT_COMPONENT: ${CVAT_COMPONENT}"' in build_script
    assert "semantic-launcher)" in build_script
    from k8s.images.native_image_catalog import load_native_image_catalog

    images = {(entry.family, entry.component): entry for entry in load_native_image_catalog()}
    assert images[("cvat", "yolo26")].name == "cvat-yolo26-shim"
    assert images[("cvat", "gateway")].name == "cvat-serverless-gateway"
    assert 'cp -R "${root}/yolo/yolo26_shim"' in build_script
    assert 'cp -R "${root}/yolo/serverless_gateway"' in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/config/__init__.py"'
        in build_script
    )
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "common/io/file_hashes.py"'
        in build_script
    )
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/cvat/cvat_shi'
        'm_support.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/cvat/cvat_shi'
        'm_contracts.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/cvat/cvat_shi'
        'm_routes.py"'
    ) in build_script
    assert (
        'k8s_image_stage_source_file "${root}" "${tmpdir}/context" "yolo/cvat/cvat_shi'
        'm_http.py"'
    ) in build_script
    assert (
        'if [[ "${CVAT_COMPONENT}" == "sam3" || "${CVAT_COMPONENT}" == "yolo26" '
        '|| "${CVAT_COMPONENT}" == "gateway" ]]; then'
    ) in build_script
    assert (
        "COPY yolo/cvat/cvat_shim_routes.py /app/yolo/cvat/cvat_shim_routes.py"
        in gateway_dockerfile
    )
    assert "k8s_image_render_archive_job" in build_script
    assert "k8s_image_registry_digest" in build_script
    assert 'IMAGE_PUBLISH_PARALLEL_COPIES="${IMAGE_PUBLISH_PARALLEL_COPIES}"' in build_script


def test_detector_activation_requires_a_ready_service_and_gateway_discovery() -> None:
    """Keep the live detector transition explicit instead of auto-scaling unchecked weights."""
    script = Path("yolo/scripts/activate_cvat_yolo26_model.sh").read_text(encoding="utf-8")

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
def test_predict_keeps_the_head_iou_detections_and_mask_size(
    monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Keep the 8.4.121 one-to-one head, IoU, detections, and mask size after the upgrade.

    Ultralytics 8.4.228 uses the one-to-many head with external NMS, an IoU of 0.5, 1,000
    detections, and full-size masks unless the caller sets these values.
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
    assert (args["nms"], args["iou"], args["max_det"], args["retina_masks"]) == (
        False,
        0.7,
        300,
        False,
    )
    assert args.get("conf") == (0.4 if kind == "instance" else None)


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
    dockerfile = Path("yolo/k8s/Dockerfile.cvat-yolo26-shim").read_text(encoding="utf-8")
    notebook = Path("notebooks/images/Dockerfile.yolo-jupyterhub").read_text(encoding="utf-8")
    assert dockerfile.splitlines()[0] == notebook.splitlines()[0]
    assert "assert ultralytics.__version__ == '8.4.228'" in dockerfile
    pins = _pinned_install(
        "yolo/k8s/Dockerfile.cvat-yolo26-shim", "yolo/yolo26_shim/requirements.txt"
    )
    for pin in ("ultralytics==8.4.228", "opencv-python==4.11.0.86", "fastapi==0.141.1"):
        assert pin in pins


def test_gateway_runs_exact_pins_on_the_newest_stable_python() -> None:
    """Keep the gateway on Python 3.15, because its compiled packages ship 3.15 wheels."""
    dockerfile = Path("yolo/k8s/Dockerfile.cvat-serverless-gateway").read_text(
        encoding="utf-8"
    )
    assert dockerfile.startswith(
        "FROM python:3.15.2-slim-trixie@"
        "sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e\n"
    )
    pins = _pinned_install(
        "yolo/k8s/Dockerfile.cvat-serverless-gateway",
        "yolo/serverless_gateway/requirements.txt",
    )
    for pin in ("fastapi==0.165.2", "starlette==1.10.0", "uvicorn==0.55.0", "uvloop==0.23.0"):
        assert pin in pins


def _model_sync_script(deployment: str, model_dir: Path) -> str:
    """Return a shim Deployment's model-sync script, writing to ``model_dir``."""
    documents = yaml.safe_load_all(Path("yolo/k8s/cvat-yolo26-shims.yaml").read_text())
    manifest = next(
        document
        for document in documents
        if document
        and document["kind"] == "Deployment"
        and document["metadata"]["name"] == deployment
    )
    (init,) = manifest["spec"]["template"]["spec"]["initContainers"]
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
    (stub_dir / "aws").write_text(
        "#!/bin/sh\n" + "".join(f'printf x > "{model_dir / name}"\n' for name in staged)
    )
    (stub_dir / "aws").chmod(0o755)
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
