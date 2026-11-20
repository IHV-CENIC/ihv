"""Keep trainer code in a pinned image while preserving the assigned run resources."""

import copy
import json
import importlib.util
from pathlib import Path
import sys

import pytest

from ingestion.kubernetes.splat_training_image import use_training_runtime_image


IMAGE = "registry.example/ihv/splat-runtime@sha256:" + "a" * 64
HASHES = {"images.bin": {"bytes": 128, "sha256": "b" * 64}}


@pytest.fixture
def legacy_job():
    return {
        "metadata": {"name": "trainer"},
        "spec": {
            "template": {
                "spec": {
                    "nodeSelector": {"kubernetes.io/hostname": "qualified-node"},
                    "volumes": [
                        {"name": "code", "configMap": {"name": "old-worker-code"}},
                        {"name": "work", "persistentVolumeClaim": {"claimName": "scratch"}},
                    ],
                    "containers": [
                        {
                            "name": "train",
                            "image": "old-image",
                            "command": ["bash", "-lc"],
                            "args": ["python3 /qualification/guarded_training.py"],
                            "resources": {
                                "requests": {"cpu": "1", "memory": "4Gi", "nvidia.com/gpu": 1},
                                "limits": {
                                    "cpu": "1200m",
                                    "memory": "4800Mi",
                                    "nvidia.com/gpu": 1,
                                },
                            },
                            "env": [
                                {"name": "SCENE_DIR", "value": "/workspace/new-capture"},
                                {"name": "GPU_IDLE_HARD_SECONDS", "value": "900"},
                                {
                                    "name": "PYTHONPATH",
                                    "value": "/qualification:/cached-wheel",
                                },
                            ],
                            "volumeMounts": [
                                {
                                    "name": "code",
                                    "mountPath": "/qualification",
                                    "readOnly": True,
                                },
                                {"name": "work", "mountPath": "/workspace"},
                            ],
                        }
                    ],
                }
            }
        },
    }


def test_image_worker_needs_no_configmap_and_preserves_the_run_contract(legacy_job):
    before = copy.deepcopy(legacy_job)
    result = use_training_runtime_image(legacy_job, image=IMAGE, input_model_hashes=HASHES)
    assert legacy_job == before
    pod = result["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["image"] == IMAGE
    assert not any("configMap" in volume for volume in pod["volumes"])
    assert container["volumeMounts"] == [{"name": "work", "mountPath": "/workspace"}]
    assert (
        container["resources"]
        == before["spec"]["template"]["spec"]["containers"][0]["resources"]
    )
    assert pod["nodeSelector"] == {"kubernetes.io/hostname": "qualified-node"}
    env = {row["name"]: row["value"] for row in container["env"]}
    assert env["SCENE_DIR"] == "/workspace/new-capture"
    assert env["GPU_IDLE_HARD_SECONDS"] == "900"
    assert json.loads(env["SPLAT_INPUT_MODEL_HASHES_JSON"]) == HASHES
    assert "/cached-wheel" in env["PYTHONPATH"].split(":")
    assert container["command"] == ["python3", "/opt/splat/runtime/guarded_training.py"]
    assert "args" not in container


@pytest.mark.parametrize("image", ["registry.example/worker:latest", "worker@sha256:bad"])
def test_mutable_or_invalid_image_is_rejected(legacy_job, image):
    with pytest.raises(ValueError, match="digest"):
        use_training_runtime_image(legacy_job, image=image, input_model_hashes=HASHES)


def test_model_hash_config_cannot_escape_the_native_model(legacy_job):
    with pytest.raises(ValueError, match="model"):
        use_training_runtime_image(
            legacy_job, image=IMAGE, input_model_hashes={"../other.bin": HASHES["images.bin"]}
        )


def test_shared_code_volume_is_not_removed_from_an_unqualified_sidecar(legacy_job):
    legacy_job["spec"]["template"]["spec"]["containers"].append(
        {"name": "other", "volumeMounts": [{"name": "code", "mountPath": "/other"}]}
    )
    with pytest.raises(ValueError, match="single"):
        use_training_runtime_image(legacy_job, image=IMAGE, input_model_hashes=HASHES)


def test_image_guard_enforces_the_shared_gpu_idle_hard_limit_before_start(tmp_path):
    path = (
        Path(__file__).resolve().parents[2]
        / "splat/images/splat-trainer/runtime/gpu_idle_guard.py"
    )
    spec = importlib.util.spec_from_file_location("image_gpu_idle_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with (tmp_path / "log").open("w") as log:
        with pytest.raises(ValueError, match="900"):
            module.run_guarded(
                [sys.executable, "-c", "pass"],
                log=log,
                trace=tmp_path / "trace.csv",
                policy={"soft_seconds": 300, "hard_seconds": 3600},
                timeout=5,
            )
