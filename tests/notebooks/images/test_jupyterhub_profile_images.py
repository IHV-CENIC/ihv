"""Pinned notebook image, shared build recipe, and env check Pod contracts."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from k8s.images.native_image_catalog import load_native_image_catalog

from dev.tools.image_pins import parse
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned, from_images
from tests.support.jupyterhub_profile_test_support import (
    CUSTOM_PROFILES,
    REPO_ROOT,
    _load_yaml,
    _profile,
    custom_profile_image,
)
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.python_pin_support import (
    distribution,
    image_packages,
    pip_requirements,
    requirement_name,
)
from tests.support.shell_script_test_support import write_executable

YOLO_CONTEXT_FILES = (
    "ultralytics_yolov8_quickstart_workflow.ipynb",
    "yolo_training_inference_workflow.ipynb",
    "yolov8_custom_object_detection_workflow.ipynb",
    "yolo26_vineyard_semantic_workflow.ipynb",
    "vineyard_semantic_dataset.py",
)
BUILT_PROFILES = ("yolo", "sam3", "nerfstudio", "sensor")


def _dockerfile(profile_name: str) -> str:
    """Return the tracked Dockerfile of one built notebook profile."""

    path = REPO_ROOT / f"notebooks/images/Dockerfile.{profile_name}-jupyterhub"
    return path.read_text(encoding="utf-8")


def _check_pod_path(profile_name: str) -> Path:
    """Return the path of the env check Pod manifest of one notebook profile."""

    return REPO_ROOT / f"notebooks/k8s/check-{profile_name}-jupyterhub-env/pod.yaml"


def _check_script(profile_name: str) -> str:
    """Return the Python script that the env check Pod of one notebook profile runs."""

    folder = REPO_ROOT / f"notebooks/k8s/check-{profile_name}-jupyterhub-env"
    return (folder / f"check_{profile_name}_env.py").read_text(encoding="utf-8")


def _pins(profile_name: str) -> dict[str, str]:
    """Return the versions that one built notebook image installs, by normalized name.

    The versions come from the ``pip install`` arguments of the Dockerfile and from the
    requirements and constraints files that it copies. The check Pod compares exact
    versions, so each package names ``==``.
    """

    path = f"notebooks/images/Dockerfile.{profile_name}-jupyterhub"
    image_packages(path)
    pins: dict[str, str] = {}
    for requirement in pip_requirements(path):
        version = requirement.partition("==")[2]
        assert re.fullmatch(r"[\w.+!]+", version), f"{path}: {requirement}"
        pins[requirement_name(requirement)] = version
    return pins


def _expected_versions(script: str) -> dict[str, str]:
    """Return the ``expected_versions`` literal of an env check script by normalized name."""

    for node in ast.walk(ast.parse(script)):
        if isinstance(node, ast.Assign) and [
            getattr(target, "id", None) for target in node.targets
        ] == ["expected_versions"]:
            versions = ast.literal_eval(node.value)
            return {distribution(name): version for name, version in versions.items()}
    raise AssertionError("the env check Pod must assign expected_versions")


def test_shared_builder_publishes_each_profile_image_repository() -> None:
    """Build each profile image from its tracked Dockerfile into the repository it runs."""

    entries = {entry.component: entry for entry in load_native_image_catalog()}
    for display_name in CUSTOM_PROFILES:
        entry = entries[f"{display_name.lower()}-notebook"]

        assert entry.family == "runtime"
        assert (
            entry.dockerfile
            == f"notebooks/images/Dockerfile.{display_name.lower()}-jupyterhub"
        )
        assert custom_profile_image(display_name).startswith(
            f"gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/{entry.name}@"
        )


def test_env_checks_expect_every_dockerfile_pin() -> None:
    """Keep each env check Pod on the exact package versions of its Dockerfile."""

    for profile_name in BUILT_PROFILES:
        assert _expected_versions(_check_script(profile_name)) == _pins(profile_name)


def test_custom_profiles_and_smoke_pods_share_immutable_release_images() -> None:
    """Keep each check pod on the exact image selected by its production profile."""

    for profile_name in CUSTOM_PROFILES:
        check_pod = _load_yaml(_check_pod_path(profile_name.lower()))

        assert check_pod["spec"]["containers"][0]["image"] == custom_profile_image(
            profile_name
        )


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
        upstream_image = parse(snapshot)
        assert_pinned(
            base.removeprefix("FROM "), upstream_image.name, re.escape(upstream_image.tag)
        )


def test_yolo_image_stages_tracked_notebooks_for_a_visible_home_symlink() -> None:
    """Keep the YOLO notebook payload, base, and JupyterLab entrypoint pinned."""

    dockerfile = _dockerfile("yolo")

    copied = re.search(
        r"^COPY (.+?) /usr/local/share/ihv-notebooks/$",
        dockerfile.replace("\\\n    ", ""),
        re.MULTILINE,
    )
    assert copied is not None
    assert [Path(path).name for path in copied.group(1).split()] == list(YOLO_CONTEXT_FILES)
    assert "ln -sfnT /usr/local/share/ihv-notebooks /home/jovyan/ihv-notebooks" in dockerfile
    # Pin the digest, so a rebuild uses the same base even if the tag moves.
    assert dockerfile.startswith("FROM ")
    assert_pinned(
        from_images(dockerfile)[0][0],
        "quay.io/jupyter/pytorch-notebook",
        r"cuda13-\d{4}-\d{2}-\d{2}",
    )
    # tests/dev/test_container_dependency_pins.py checks the kubectl version.
    assert 'kubectl_version="v' in dockerfile
    packages = _pins("yolo")
    assert {
        "ultralytics",
        "opencv-python",
        "boto3",
        "python-dotenv",
        "numpy",
    } <= packages.keys()
    assert "opencv-python-headless" not in packages


def test_yolo_check_manifest_uses_profile_image_and_mounts() -> None:
    """Keep the check manifest aligned with the JupyterHub profile image."""
    check_pod = _load_yaml(_check_pod_path("yolo"))

    check_container = check_pod["spec"]["containers"][0]
    assert check_container["image"] == _profile("YOLO")["kubespawner_override"]["image_spec"]
    script = _check_script("yolo")
    assert "ultralytics" in script
    assert "/usr/local/share/ihv-notebooks" in script
    for notebook_name in YOLO_CONTEXT_FILES:
        assert notebook_name in script
    assert check_container["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }

    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in check_pod["spec"]["volumes"]
        if "persistentVolumeClaim" in volume
    }
    assert claims["ihv-data-cephfs"] == "ihv-data-cephfs-west-v1"
    assert claims["cvat-backend-data"] == "cvat-backend-data-west-v1"


def test_sam3_check_manifest_uses_profile_image_mounts_and_token() -> None:
    """Keep the SAM3 check manifest aligned with the JupyterHub profile image."""
    check_pod = _load_yaml(_check_pod_path("sam3"))

    packages = _pins("sam3")
    assert {"transformers", "huggingface-hub", "accelerate", "opencv-python-headless"} <= (
        packages.keys()
    )

    check_container = check_pod["spec"]["containers"][0]
    assert check_container["image"] == _profile("SAM3")["kubespawner_override"]["image_spec"]
    assert "AutoModel" in _check_script("sam3")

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


def _script_constants(script: str) -> dict[str, Any]:
    """Return the literal constants that the script of an env check Pod assigns."""

    return {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse(script).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Constant | ast.Tuple)
    }


def _code_cells(name: str) -> list[str]:
    """Return the source of each code cell of a packaged sensor notebook."""

    path = REPO_ROOT / f"notebooks/sensor-notebooks/{name}"
    cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
    return ["".join(cell["source"]) for cell in cells if cell["cell_type"] == "code"]


def test_sensor_check_manifest_uses_profile_image_and_notebook_lines() -> None:
    """Keep the sensor check on the profile image and on lines that its notebooks have."""

    check_pod = _load_yaml(_check_pod_path("sensor"))
    check_container = check_pod["spec"]["containers"][0]
    override = _profile("Sensor Data")["kubespawner_override"]
    assert check_container["image"] == override["image_spec"]
    assert_pinned(check_container["image"], f"{OUR_REGISTRY}ihv-sensor-jupyterhub")
    assert check_pod["spec"]["securityContext"]["runAsUser"] == override["uid"]
    assert check_pod["spec"]["nodeSelector"] == override["node_selector"]

    constants = _script_constants(_check_script("sensor"))
    for name, lines in (
        ("influx-sensor-export.ipynb", [constants["EXPORT_FORMATS"]]),
        ("sensor-data-analysis.ipynb", list(constants["SEASON"])),
    ):
        cells = _code_cells(name)
        for line in lines:
            assert sum(cell.count(line) for cell in cells) == 1, (name, line)


def test_nerfstudio_profile_pins_upstream_and_jupyter_releases() -> None:
    """Keep the wrapper on reproducible latest stable upstream components."""

    dockerfile = _dockerfile("nerfstudio")

    assert_pinned(
        from_images(dockerfile)[0][0],
        "ghcr.io/nerfstudio-project/nerfstudio",
        r"\d+\.\d+\.\d+",
    )
    assert {
        "jupyterhub",
        "jupyter-server-terminals",
        "jupyterlab",
        "notebook",
        "jupyter-server",
        "jupyterlab-server",
        "jupyter-builder",
        "typing-extensions",
        "ninja",
        "pip",
    } <= _pins("nerfstudio").keys()
    assert "python -m pip check" in dockerfile
    assert 'kubectl_version="v' in dockerfile


@pytest.mark.parametrize(
    ("component", "new_run"), [("nerfstudio-notebook", "false"), ("yolo-notebook", "true")]
)
def test_nerfstudio_builder_records_replaced_package_metadata_deletions(
    tmp_path: Path, component: str, new_run: str
) -> None:
    """Keep stale base-image dist-info out of the published Nerfstudio wrapper image."""

    root = tmp_path / "checkout"
    for relative in (
        "k8s/images/build_runtime_image_in_k8s.sh",
        "k8s/images/k8s_image_build_common.sh",
        "k8s/images/k8s_image_build_resources.sh",
        "k8s/images/k8s_runtime_images.sh",
        "k8s/images/native-image-catalog.tsv",
        "k8s/jobs/manifest_rendering.sh",
        "splat/k8s/jobs/build-train-image.job.yaml",
        f"notebooks/images/Dockerfile.{component.removesuffix('-notebook')}-jupyterhub",
    ):
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / relative, root / relative)
    (tmp_path / "bin").mkdir()
    write_executable(root / "k8s/images/upload_buildctx_from_archive.sh", "#!/bin/sh\n")
    write_executable(root / "k8s/jobs/wait_job.sh", "#!/bin/sh\nexit 99\n")
    write_executable(tmp_path / "bin/kubectl", '#!/bin/sh\ncat >"$MANIFEST"\n')
    archive = tmp_path / "context.tgz"
    archive.write_bytes(b"prepared context")
    manifest = tmp_path / "job.yaml"
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("IHV_IMAGE_BUILD_", "IMAGE_BUILD_", "BUILD_CONTEXT_"))
    }

    result = subprocess.run(
        ["bash", str(root / "k8s/images/build_runtime_image_in_k8s.sh")],
        env={
            **env,
            "FIELD_CAPTURE_COMPONENT": component,
            "BUILD_CONTEXT_INPUT": str(archive),
            "MANIFEST": str(manifest),
            "PATH": str(tmp_path / "bin") + os.pathsep + env["PATH"],
        },
        capture_output=True,
        text=True,
        timeout=60,
    )

    # The recorded wait stops the build after the Job is applied.
    assert result.returncode == 99, result.stderr
    spec = pod_spec_of(_load_yaml(manifest))
    # Kaniko builds and pushes in the main container since the direct push in 84613d01.
    builder = next(
        container for container in spec["containers"] if container["name"] == "kaniko-build"
    )
    assert "--snapshot-mode=redo" in builder["args"]
    assert f"--use-new-run={new_run}" in builder["args"]
