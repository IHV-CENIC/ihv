"""Contracts for the staged YOLO26 CVAT detector and gateway integration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from yolo.serverless_gateway.registry import discover
from yolo.scripts import write_yolo26_cvat_provenance as provenance_writer
from yolo.yolo26_shim import backends, cvat, model_artifacts


def test_semantic_detector_advertises_only_reviewable_vineyard_labels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CVAT should see semantic regions as a detector, never instance truth."""
    monkeypatch.setenv("YOLO26_MODEL_KIND", "semantic")
    document = cvat.function_document("pth-ultralytics-yolo26m-sem-vineyard-review")
    annotations = document["metadata"]["annotations"]

    assert annotations["type"] == "detector"
    assert annotations["model_role"] == "semantic"
    assert json.loads(annotations["spec"]) == [
        {"name": "canopy", "type": "mask"},
        {"name": "ground_soil", "type": "mask"},
        {"name": "sky_road", "type": "mask"},
        {"name": "trellis_row", "type": "mask"},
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
        "mask": [1, 2, 1, 0, 0, 1, 1],
    }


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
    yolo = FakeUpstream("pth-ultralytics-yolo26m-sem-vineyard-review")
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
        ("cvat-yolo26-sem-shim", "_cvat/models/yolo26m-sem-vineyard-review", "semantic"),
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
    build_script = Path("yolo/scripts/build_cvat_yolo26_images.sh").read_text(encoding="utf-8")
    build_job = Path("yolo/k8s/build-cvat-yolo26-images.job.yaml").read_text(encoding="utf-8")

    assert env["CVAT_SERVERLESS_UPSTREAMS"].split(",") == [
        "http://cvat-sam3-shim:8070",
        "http://cvat-yolo26-sem-shim:8070",
        "http://cvat-yolo26-seg-shim:8070",
    ]
    assert env["CVAT_UPSTREAM_TIMEOUT_SECONDS"] == "2"
    assert "build-cvat-yolo26-images" in build_script
    assert "cvat_shim_support.py=${YOLO_DIR}/cvat_shim_support.py" in build_script
    assert "cvat_shim_contracts.py=${YOLO_DIR}/cvat_shim_contracts.py" in build_script
    assert "cvat_shim_routes.py=${YOLO_DIR}/cvat_shim_routes.py" in build_script
    assert "cvat_shim_http.py=${YOLO_DIR}/cvat_shim_http.py" in build_script
    assert (
        "yolo26_model_artifacts.py=${YOLO_DIR}/yolo26_shim/model_artifacts.py" in build_script
    )
    assert "stage-yolo26-base" in build_job
    assert "cp /source/cvat_shim_support.py /workspace/yolo/cvat_shim_support.py" in build_job
    assert (
        "cp /source/cvat_shim_contracts.py /workspace/yolo/cvat_shim_contracts.py" in build_job
    )
    assert "cp /source/cvat_shim_routes.py /workspace/yolo/cvat_shim_routes.py" in build_job
    assert "cp /source/cvat_shim_http.py /workspace/yolo/cvat_shim_http.py" in build_job
    assert (
        "cp /source/yolo26_model_artifacts.py "
        "/workspace/yolo/yolo26_shim/model_artifacts.py" in build_job
    )
    assert "blobs/uploads/?mount=${digest}" in build_job
    assert (
        "yolo-jupyterhub@sha256:e3ce29fa867049ac635c213e11fa7c9f369fe45585e96132976360169cc43e24"
        in build_job
    )
    assert "cvat-yolo26-shim:20260725-yolo26" in build_job
    assert "cvat-serverless-gateway:20260725-yolo26" in build_job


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


def test_checkpoint_digest_has_one_owner_for_provenance_and_runtime(tmp_path: Path) -> None:
    """Keep sidecar creation and detector validation on the same digest implementation."""

    checkpoint = tmp_path / "best.pt"
    checkpoint.write_bytes(b"reviewed-yolo26-instance-checkpoint")

    assert model_artifacts.sha256_file(checkpoint) == (
        "f2e832f9ba1d2ddbad3c355c8ff47733e5af9574238f3ea646e8acdf8bc478a9"
    )
    assert provenance_writer._sha256_file is model_artifacts.sha256_file
    assert backends._sha256_file is model_artifacts.sha256_file
    assert "sha256" not in provenance_writer.__dict__
    assert "_sha256" not in backends.__dict__
    assert model_artifacts.__all__ == ["sha256_file"]
