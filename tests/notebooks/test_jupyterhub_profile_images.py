"""Pinned notebook image, build context, and env check Pod contracts."""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

import pytest

from tests.support.jupyterhub_profile_test_support import (
    CUSTOM_PROFILE_IMAGES,
    REPO_ROOT,
    _load_yaml,
    _profile,
)

YOLO_CONTEXT_FILES = (
    "ultralytics_yolov8_quickstart_workflow.ipynb",
    "yolo_training_inference_workflow.ipynb",
    "yolov8_custom_object_detection_workflow.ipynb",
    "yolo26_vineyard_semantic_workflow.ipynb",
    "vineyard_semantic_dataset.py",
)
# The files that each built profile copies into its build context, after its Dockerfile.
BUILD_CONTEXT_FILES: dict[str, tuple[str, ...]] = {
    "yolo": YOLO_CONTEXT_FILES,
    "sam3": (),
    "nerfstudio": (),
}
BUILT_PROFILES = tuple(BUILD_CONTEXT_FILES)
SYNC_SCRIPT = REPO_ROOT / "notebooks/scripts/sync_image_build_context.sh"
PIN_PATTERN = r"""["']([A-Za-z0-9][\w.-]*)==([^"'\s]+)["']"""


def _dockerfile(profile_name: str) -> str:
    """Return the tracked Dockerfile of one built notebook profile."""

    path = REPO_ROOT / f"notebooks/images/Dockerfile.{profile_name}-jupyterhub"
    return path.read_text(encoding="utf-8")


def _build_job_path(profile_name: str) -> Path:
    """Return the path of the build Job manifest of one built notebook profile."""

    return REPO_ROOT / f"notebooks/k8s/build-{profile_name}-jupyterhub.job.yaml"


def _check_pod_path(profile_name: str) -> Path:
    """Return the path of the env check Pod manifest of one notebook profile."""

    return REPO_ROOT / f"notebooks/k8s/check-{profile_name}-jupyterhub-env.pod.yaml"


def _distribution(name: str) -> str:
    """Normalize a distribution name as pip does, so two spellings compare equal."""

    return re.sub(r"[-_.]+", "-", name).lower()


def _pins(dockerfile: str) -> dict[str, str]:
    """Return the quoted ``name==version`` pins of a Dockerfile by normalized name."""

    pins = re.findall(PIN_PATTERN, dockerfile)
    # Fail on a pin that PIN_PATTERN skips, such as an unquoted pin or a pin with extras.
    assert len(pins) == dockerfile.count("=="), "write each pin as a quoted name==version"
    return {_distribution(name): version for name, version in pins}


def _expected_versions(check_pod: dict[str, Any]) -> dict[str, str]:
    """Return the ``expected_versions`` literal of an env check Pod by normalized name."""

    container = check_pod["spec"]["containers"][0]
    script = (container.get("command", []) + container.get("args", []))[-1]
    for node in ast.walk(ast.parse(script)):
        if isinstance(node, ast.Assign) and [
            getattr(target, "id", None) for target in node.targets
        ] == ["expected_versions"]:
            versions = ast.literal_eval(node.value)
            return {_distribution(name): version for name, version in versions.items()}
    raise AssertionError("the env check Pod must assign expected_versions")


def test_profile_build_jobs_copy_the_tracked_build_context() -> None:
    """Build each image from its tracked Dockerfile, so that each Dockerfile has one copy."""

    for profile_name in BUILT_PROFILES:
        manifest = _build_job_path(profile_name).read_text(encoding="utf-8")
        spec = _load_yaml(_build_job_path(profile_name))["spec"]["template"]["spec"]
        copier = next(
            container
            for container in spec["initContainers"]
            if container["name"] == "copy-build-context"
        )
        volume = next(item for item in spec["volumes"] if item["name"] == "build-context")

        assert copier["command"] == ["sh", "-c", "cp /build-context/* /workspace/"]
        assert {
            "name": "build-context",
            "mountPath": "/build-context",
            "readOnly": True,
        } in copier["volumeMounts"]
        assert volume["configMap"] == {"name": f"{profile_name}-jupyterhub-build-context"}
        dockerfile = _dockerfile(profile_name)
        base = dockerfile.splitlines()[0]
        assert base.startswith("FROM ") and base not in manifest
        copied_pins = [
            f"{name}=={version}"
            for name, version in re.findall(PIN_PATTERN, dockerfile)
            if f"{name}=={version}" in manifest
        ]
        assert copied_pins == []


@pytest.mark.parametrize(("profile_name", "context_files"), list(BUILD_CONTEXT_FILES.items()))
def test_build_context_sync_copies_the_tracked_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile_name: str,
    context_files: tuple[str, ...],
) -> None:
    """Run the real sync command with a local kubectl that records the ConfigMap."""

    fake = tmp_path / "bin/kubectl"
    fake.parent.mkdir()
    capture = tmp_path / "configmap.json"
    fake.write_text(
        f"#!{sys.executable}\n"
        + """import json, os, pathlib, sys
if "create" in sys.argv:
    name = sys.argv[sys.argv.index("configmap") + 1]
    pairs = [
        arg.removeprefix("--from-file=").split("=", 1)
        for arg in sys.argv
        if arg.startswith("--from-file=")
    ]
    pathlib.Path(os.environ["CONFIGMAP_CAPTURE"]).write_text(json.dumps([name, pairs]))
    print("apiVersion: v1\\nkind: ConfigMap\\nmetadata: {name: fixture}")
else:
    assert "apply" in sys.argv and sys.stdin.read().startswith("apiVersion: v1")
"""
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(fake.parent) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("CONFIGMAP_CAPTURE", str(capture))

    subprocess.run(
        # The stock /bin/bash is version 3.2 on macOS, so the empty context arrays run there.
        ["/bin/bash", str(SYNC_SCRIPT), profile_name],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )

    name, pairs = json.loads(capture.read_text())
    sources = {key: Path(value) for key, value in pairs}
    assert name == f"{profile_name}-jupyterhub-build-context"
    assert len(pairs) == len(sources) == len(context_files) + 1
    assert sources["Dockerfile"].read_text(encoding="utf-8") == _dockerfile(profile_name)
    for key in context_files:
        assert sources[key].name == key and sources[key].is_file()


def test_build_context_sync_rejects_an_unknown_profile(tmp_path: Path) -> None:
    """Stop before kubectl runs when the profile has no build context."""

    result = subprocess.run(
        ["/bin/bash", str(SYNC_SCRIPT), "sensor"],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        timeout=15,
    )

    assert result.returncode == 2
    assert "usage: sync_image_build_context.sh <yolo|sam3|nerfstudio>" in result.stderr


def test_env_checks_expect_every_dockerfile_pin() -> None:
    """Keep each env check Pod on the exact package versions of its Dockerfile."""

    for profile_name in BUILT_PROFILES:
        check_pod = _load_yaml(_check_pod_path(profile_name))

        assert _expected_versions(check_pod) == _pins(_dockerfile(profile_name))


def test_custom_profiles_and_smoke_pods_share_immutable_release_images() -> None:
    """Keep each check pod on the exact image selected by its production profile."""

    for profile_name, expected_image in CUSTOM_PROFILE_IMAGES.items():
        profile = _profile(profile_name)["kubespawner_override"]
        check_pod = _load_yaml(_check_pod_path(profile_name.lower()))

        assert profile["image_spec"] == expected_image
        assert check_pod["spec"]["containers"][0]["image"] == expected_image


def test_custom_images_start_from_the_upstream_profile_snapshots() -> None:
    """Start each custom image from the snapshot of its upstream profile."""

    for profile_name, upstream in (
        ("yolo", "Pytorch"),
        ("sam3", "Pytorch"),
        ("sensor", "Scipy"),
    ):
        snapshot = _profile(upstream)["kubespawner_override"]["image_spec"]
        base = next(
            line for line in _dockerfile(profile_name).splitlines() if line.startswith("FROM ")
        )

        # Pin the digest too, so a rebuild uses the same base even if the tag moves.
        assert base.startswith(f"FROM {snapshot}@sha256:"), (profile_name, base)


def test_yolo_image_stages_tracked_notebooks_for_a_visible_home_symlink() -> None:
    """Keep the YOLO notebook payload, base, and JupyterLab entrypoint pinned."""

    dockerfile = _dockerfile("yolo")

    assert "COPY *.ipynb vineyard_semantic_dataset.py /usr/local/share/ihv-notebooks/" in (
        dockerfile
    )
    assert "ln -sfnT /usr/local/share/ihv-notebooks /home/jovyan/ihv-notebooks" in dockerfile
    # Pin the digest, so a rebuild uses the same base even if the tag moves.
    assert dockerfile.startswith(
        "FROM quay.io/jupyter/pytorch-notebook:cuda13-2026-12-07@"
        "sha256:29a3153db6aecbf3576f72cc233a1a8bc49895c9d2d4049d06b7907598c5175b\n"
    )
    assert 'kubectl_version="v1.34.10"' in dockerfile
    for pin in (
        "ultralytics==8.4.229",
        "opencv-python==5.1.0.95",
        "boto3==1.44.19",
        "python-dotenv==1.2.4",
        "numpy==2.5.5",
    ):
        assert pin in dockerfile
    assert "opencv-python-headless" not in dockerfile


def test_yolo_build_and_check_manifests_use_profile_image_and_mounts() -> None:
    """Keep the build/check manifests aligned with the JupyterHub profile image."""
    build_job = _load_yaml(_build_job_path("yolo"))
    check_pod = _load_yaml(_check_pod_path("yolo"))

    init_args = [
        arg
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        for arg in container.get("args", [])
    ]
    assert any("yolo-jupyterhub:latest" in arg for arg in init_args)

    check_container = check_pod["spec"]["containers"][0]
    assert check_container["image"] == _profile("YOLO")["kubespawner_override"]["image_spec"]
    assert "ultralytics" in check_container["args"][0]
    assert "/usr/local/share/ihv-notebooks" in check_container["args"][0]
    for notebook_name in YOLO_CONTEXT_FILES:
        assert notebook_name in check_container["args"][0]
    assert check_container["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }

    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in check_pod["spec"]["volumes"]
    }
    assert claims["ihv-data-cephfs"] == "ihv-data-cephfs-west-v1"
    assert claims["cvat-backend-data"] == "cvat-backend-data-west-v1"


def test_sam3_build_and_check_manifests_use_profile_image_mounts_and_token() -> None:
    """Keep the SAM3 build/check manifests aligned with the JupyterHub profile image."""
    build_job = _load_yaml(_build_job_path("sam3"))
    check_pod = _load_yaml(_check_pod_path("sam3"))

    init_args = [
        arg
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        for arg in container.get("args", [])
    ]
    assert any("sam3-jupyterhub:latest" in arg for arg in init_args)
    dockerfile = _dockerfile("sam3")
    for pin in (
        "transformers==5.26.0",
        "huggingface-hub==2.6.0",
        "accelerate==1.16.0",
        "opencv-python-headless==5.1.0.95",
    ):
        assert pin in dockerfile

    check_container = check_pod["spec"]["containers"][0]
    assert check_container["image"] == _profile("SAM3")["kubespawner_override"]["image_spec"]
    assert "AutoModel" in check_container["args"][0]

    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in check_pod["spec"]["volumes"]
        if "persistentVolumeClaim" in volume
    }
    assert claims["ihv-data-cephfs"] == "ihv-data-cephfs-west-v1"
    assert claims["cvat-backend-data"] == "cvat-backend-data-west-v1"
    secrets = {
        volume["name"]: volume["secret"]["secretName"]
        for volume in check_pod["spec"]["volumes"]
        if "secret" in volume
    }
    assert secrets["huggingface-token"] == "huggingface-token"


def test_nerfstudio_profile_pins_upstream_and_jupyter_releases() -> None:
    """Keep the wrapper on reproducible latest stable upstream components."""

    dockerfile = _dockerfile("nerfstudio")

    assert "nerfstudio:1.1.5" in dockerfile
    for pin in (
        "jupyterhub==5.5.1",
        "jupyter_server_terminals==0.5.4",
        "jupyterlab==4.6.3",
        "notebook==7.6.2",
        "jupyter_server==2.20.0",
        "jupyterlab_server==2.28.0",
        "jupyter_builder==1.2.2",
        "typing_extensions==4.16.0",
        "ninja==1.13.0",
        "pip==26.2.1",
    ):
        assert pin in dockerfile
    assert "python -m pip check" in dockerfile
    assert 'kubectl_version="v1.34.10"' in dockerfile
    assert "nerfstudio:latest" not in dockerfile


def test_nerfstudio_builder_records_replaced_package_metadata_deletions() -> None:
    """Keep stale base-image dist-info out of the published wrapper image."""

    build_job = _load_yaml(_build_job_path("nerfstudio"))
    builder = next(
        container
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        if container["name"] == "kaniko-build"
    )

    assert "--snapshot-mode=redo" in builder["args"]
    assert "--use-new-run" not in builder["args"]
