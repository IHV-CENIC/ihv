"""Pinned notebook image, build payload, and smoke manifest contracts."""

from __future__ import annotations

import re

from tests.support.jupyterhub_profile_test_support import (
    CUSTOM_PROFILE_IMAGES,
    REPO_ROOT,
    _load_yaml,
    _profile,
)


def _normalized_dockerfile(source: str) -> tuple[str, ...]:
    """Return functional Dockerfile lines without presentation-only differences."""

    return tuple(
        re.sub(r"\s+", " ", line.strip())
        for line in source.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


def test_profile_build_jobs_embed_the_canonical_dockerfiles() -> None:
    """Prevent standalone cluster builds from drifting from local image definitions."""

    for profile_name in ("yolo", "sam3", "nerfstudio"):
        dockerfile = (
            REPO_ROOT / f"notebooks/images/Dockerfile.{profile_name}-jupyterhub"
        ).read_text(encoding="utf-8")
        build_job = _load_yaml(
            REPO_ROOT / f"notebooks/k8s/build-{profile_name}-jupyterhub.job.yaml"
        )
        writer = next(
            argument
            for container in build_job["spec"]["template"]["spec"]["initContainers"]
            for argument in container.get("args", [])
            if "cat > /workspace/Dockerfile <<'EOF'" in argument
        )
        embedded = writer.split("cat > /workspace/Dockerfile <<'EOF'\n", 1)[1].split(
            "\nEOF", 1
        )[0]

        assert _normalized_dockerfile(embedded) == _normalized_dockerfile(dockerfile)


def test_custom_profiles_and_smoke_pods_share_immutable_release_images() -> None:
    """Keep each check pod on the exact image selected by its production profile."""

    for profile_name, expected_image in CUSTOM_PROFILE_IMAGES.items():
        profile = _profile(profile_name)["kubespawner_override"]
        check_name = profile_name.lower()
        check_pod = _load_yaml(
            REPO_ROOT / f"notebooks/k8s/check-{check_name}-jupyterhub-env.pod.yaml"
        )

        assert profile["image_spec"] == expected_image
        assert check_pod["spec"]["containers"][0]["image"] == expected_image


def test_yolo_build_stages_tracked_notebooks_for_a_visible_home_symlink() -> None:
    """Keep the image-build notebook source and JupyterLab entrypoint aligned."""
    notebooks_dir = REPO_ROOT / "notebooks"
    sync_script = (notebooks_dir / "scripts/sync_profile_notebooks.sh").read_text()
    dockerfile = (notebooks_dir / "images/Dockerfile.yolo-jupyterhub").read_text()
    build_job = (notebooks_dir / "k8s" / "build-yolo-jupyterhub.job.yaml").read_text()

    for notebook_name in (
        "ultralytics_yolov8_quickstart_workflow.ipynb",
        "yolo_training_inference_workflow.ipynb",
        "yolov8_custom_object_detection_workflow.ipynb",
        "yolo26_vineyard_semantic_workflow.ipynb",
        "vineyard_semantic_dataset.py",
    ):
        assert notebook_name in sync_script
    assert 'create configmap "${CONFIGMAP_NAME}"' in sync_script
    assert "--dry-run=client" in sync_script
    assert "apply -f -" in sync_script
    assert sync_script.count("kubectl -n") == 2
    for source in (dockerfile, build_job):
        assert (
            "COPY *.ipynb vineyard_semantic_dataset.py /usr/local/share/ihv-notebooks/"
            in source
        )
        assert "ln -sfnT /usr/local/share/ihv-notebooks /home/jovyan/ihv-notebooks" in source
    assert "cp /source-notebooks/*.ipynb /workspace/" in build_job
    assert "cp /source-notebooks/vineyard_semantic_dataset.py /workspace/" in build_job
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
    ):
        assert pin in dockerfile
        assert pin in build_job
    assert "opencv-python-headless" not in dockerfile
    assert "name: yolo-profile-notebooks" in build_job


def test_yolo_build_and_check_manifests_use_profile_image_and_mounts() -> None:
    """Keep the build/check manifests aligned with the JupyterHub profile image."""
    build_job = _load_yaml(REPO_ROOT / "notebooks" / "k8s" / "build-yolo-jupyterhub.job.yaml")
    check_pod = _load_yaml(
        REPO_ROOT / "notebooks" / "k8s" / "check-yolo-jupyterhub-env.pod.yaml"
    )

    init_args = [
        arg
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        for arg in container.get("args", [])
    ]
    assert any("yolo-jupyterhub:latest" in arg for arg in init_args)
    assert any("ultralytics==8.4.229" in arg for arg in init_args)
    assert any("numpy==2.5.5" in arg for arg in init_args)
    assert any("opencv-python==5.1.0.95" in arg for arg in init_args)

    check_container = check_pod["spec"]["containers"][0]
    assert check_container["image"] == _profile("YOLO")["kubespawner_override"]["image_spec"]
    assert "ultralytics" in check_container["args"][0]
    assert "/usr/local/share/ihv-notebooks" in check_container["args"][0]
    for notebook_name in (
        "ultralytics_yolov8_quickstart_workflow.ipynb",
        "yolo_training_inference_workflow.ipynb",
        "yolov8_custom_object_detection_workflow.ipynb",
        "yolo26_vineyard_semantic_workflow.ipynb",
        "vineyard_semantic_dataset.py",
    ):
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
    build_job = _load_yaml(REPO_ROOT / "notebooks" / "k8s" / "build-sam3-jupyterhub.job.yaml")
    check_pod = _load_yaml(
        REPO_ROOT / "notebooks" / "k8s" / "check-sam3-jupyterhub-env.pod.yaml"
    )

    init_args = [
        arg
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        for arg in container.get("args", [])
    ]
    assert any("sam3-jupyterhub:latest" in arg for arg in init_args)
    assert any("transformers==5.15.0" in arg for arg in init_args)
    assert any("huggingface-hub==1.28.0" in arg for arg in init_args)
    assert any("accelerate==1.14.0" in arg for arg in init_args)
    assert any("opencv-python-headless==5.0.0.93" in arg for arg in init_args)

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

    dockerfile = (REPO_ROOT / "notebooks/images/Dockerfile.nerfstudio-jupyterhub").read_text(
        encoding="utf-8"
    )
    build_job = (REPO_ROOT / "notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml").read_text(
        encoding="utf-8"
    )

    for source in (dockerfile, build_job):
        assert "nerfstudio:1.1.5" in source
        assert "jupyterhub==5.5.1" in source
        assert "jupyter_server_terminals==0.5.4" in source
        assert "jupyterlab==4.6.3" in source
        assert "notebook==7.6.2" in source
        assert "jupyter_server==2.20.0" in source
        assert "jupyterlab_server==2.28.0" in source
        assert "jupyter_builder==1.2.2" in source
        assert "typing_extensions==4.16.0" in source
        assert "ninja==1.13.0" in source
        assert "pip==26.2.1" in source
        assert "python -m pip check" in source
    assert 'kubectl_version="v1.34.10"' in dockerfile
    assert "nerfstudio:latest" not in dockerfile


def test_nerfstudio_builder_records_replaced_package_metadata_deletions() -> None:
    """Keep stale base-image dist-info out of the published wrapper image."""

    build_job = _load_yaml(REPO_ROOT / "notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml")
    builder = next(
        container
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        if container["name"] == "kaniko-build"
    )

    assert "--snapshot-mode=redo" in builder["args"]
    assert "--use-new-run" not in builder["args"]


def test_notebook_sync_uses_existing_sources_and_flat_configmap_keys(tmp_path, monkeypatch):
    """Run the real sync command with a local kubectl that validates every source file."""
    import json
    import os
    import subprocess
    import sys

    fake = tmp_path / "bin/kubectl"
    fake.parent.mkdir()
    capture = tmp_path / "sources.json"
    program = (
        f"#!{sys.executable}\n"
        + """import json,os,pathlib,sys
if 'create' in sys.argv:
 pairs=[
  arg.removeprefix('--from-file=').split('=',1)
  for arg in sys.argv if arg.startswith('--from-file=')
 ]
 assert len(pairs)==5
 for key,value in pairs:
  assert pathlib.Path(value).is_file() and pathlib.Path(value).name==key
 pathlib.Path(os.environ['SOURCE_CAPTURE']).write_text(json.dumps(pairs))
 print('apiVersion: v1\\nkind: ConfigMap\\nmetadata: {name: fixture}')
else:
 assert 'apply' in sys.argv and sys.stdin.read().startswith('apiVersion: v1')
"""
    )
    fake.write_text(program)
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(fake.parent) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("SOURCE_CAPTURE", str(capture))
    subprocess.run(
        ["bash", str(REPO_ROOT / "notebooks/scripts/sync_profile_notebooks.sh")],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    pairs = json.loads(capture.read_text())
    assert sum(key.endswith(".ipynb") for key, _ in pairs) == 4
    assert [key for key, _ in pairs if key.endswith(".py")] == ["vineyard_semantic_dataset.py"]
