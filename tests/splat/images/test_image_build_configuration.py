"""Public Splat image-builder configuration controls without cluster writes."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]
BUILDER = ROOT / "splat/images/build_images_in_k8s.sh"


@pytest.mark.parametrize("tenant,source", [("alpha", "git"), ("beta", "s3")])
@pytest.mark.parametrize("override_env", [False, True])
def test_splat_image_profile_controls_public_submission(
    tmp_path, tenant, source, override_env
):
    """Select tenant profile settings while preserving exported environment precedence."""
    values = {
        "K8S_NAMESPACE": f"tenant-{tenant}",
        "REGISTRY_REPO": f"registry.example/{tenant}",
        "REGISTRY_SECRET_NAME": f"{tenant}-registry",
        "BUILD_CONTEXT_SOURCE": source,
        "GIT_CLONE_URL": f"https://git.example/{tenant}/project.git",
        "GIT_CLONE_REF": f"release-{tenant}",
        "GIT_CLONE_SECRET_NAME": f"{tenant}-git",
        "S3_SECRET_NAME": f"{tenant}-s3",
        "S3_CONTEXT_BUCKET": f"{tenant}-context",
        "S3_CONTEXT_KEY": f"{tenant}/trainer.tgz",
        "COLMAP_S3_CONTEXT_KEY": f"{tenant}/colmap.tgz",
        "KANIKO_IMAGE": f"registry.example/{tenant}/executor:custom",
        "K8S_AWS_CLI_IMAGE": f"registry.example/{tenant}/aws-cli:custom",
        "K8S_BUILD_TOOLS_IMAGE": f"registry.example/{tenant}/build-tools:custom",
        "KANIKO_REGISTRY_MIRROR": f"mirror.example/{tenant}",
        "KANIKO_IMAGE_DOWNLOAD_RETRY": "5",
        "BUILD_COLMAP": "1",
        "BUILD_TRAIN": "0",
        "WAIT_FOR_COMPLETION": "0",
        "KUBECTL_VALIDATE": "false",
        "TAG": f"profile-{tenant}",
        "COLMAP_CONTEXT_SUBPATH": f"{tenant}-context",
        "COLMAP_GPU_ARTIFACT_DIR": f"/image-tar/{tenant}/gpu-solvers",
        "COLMAP_BASE_IMAGE": f"registry.example/{tenant}/gpu-solvers@sha256:" + "a" * 64,
        "BASE_TRAIN_IMAGE": f"registry.example/{tenant}/cached-trainer@sha256:" + "c" * 64,
        "IMAGE_BUILD_BACKOFF_LIMIT": "2",
        "IMAGE_BUILD_DEADLINE_SECONDS": "9000",
        "IMAGE_BUILD_PULL_POLICY": "Always",
        "IMAGE_BUILD_RESOURCE_COLMAP_KANIKO_MEMORY": "3Gi",
        "IMAGE_BUILD_RESOURCE_COLMAP_KANIKO_CPU": "700m",
    }
    profile = tmp_path / "profile.yaml"
    profile.write_text(yaml.safe_dump({"env": values}))
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    capture = tmp_path / "capture"
    capture.mkdir()
    write_executable(
        fake_bin / "kubectl",
        f"#!{sys.executable}\n"
        "import json, os, pathlib, shutil, sys\n"
        "if len(sys.argv) != 7 or sys.argv[3:5] != ['apply', '--validate=false']:\n"
        "    raise SystemExit('Unexpected Kubernetes call: ' + repr(sys.argv[1:]))\n"
        "target = pathlib.Path(os.environ['CAPTURE_DIRECTORY'])\n"
        "index = len(list(target.glob('*.yaml')))\n"
        "shutil.copyfile(sys.argv[-1], target / f'{index}.yaml')\n"
        "(target / f'{index}.json').write_text(json.dumps(sys.argv[1:]))\n",
    )
    env = os.environ.copy()
    for key in set(values) | {
        "BUILD_TRAIN_BASE",
        "BUILD_TRAIN_FINAL",
        "GIT_CLONE_SSH_SECRET_NAME",
        "BUILD_CONTEXT_OUTPUT",
        "SPLAT_IMAGE_BUILD_CONFIG_PATH",
        "COLMAP_IMAGE_NAME",
        "TRAIN_BASE_IMAGE_NAME",
        "TRAIN_IMAGE_NAME",
        "COLMAP_JOB_PREFIX",
        "TRAIN_BASE_JOB_PREFIX",
        "TRAIN_JOB_PREFIX",
    }:
        env.pop(key, None)
    env.update(
        PATH=f"{fake_bin}:{env['PATH']}",
        PYTHON_BIN=sys.executable,
        CAPTURE_DIRECTORY=str(capture),
        SPLAT_IMAGE_BUILD_CONFIG_PATH=str(profile),
    )
    expected = values.copy()
    if override_env:
        overrides = {
            "K8S_NAMESPACE": f"override-{tenant}",
            "REGISTRY_REPO": f"registry.example/override-{tenant}",
            "KANIKO_IMAGE": f"registry.example/override-{tenant}/executor:custom",
            "COLMAP_BASE_IMAGE": (
                f"registry.example/override-{tenant}/gpu-solvers@sha256:" + "b" * 64
            ),
            "BASE_TRAIN_IMAGE": (
                f"registry.example/override-{tenant}/cached-trainer@sha256:" + "d" * 64
            ),
            "K8S_AWS_CLI_IMAGE": f"registry.example/override-{tenant}/aws-cli:custom",
            "K8S_BUILD_TOOLS_IMAGE": f"registry.example/override-{tenant}/build-tools:custom",
            "COLMAP_S3_CONTEXT_KEY": f"override-{tenant}/colmap.tgz",
            "IMAGE_BUILD_RESOURCE_COLMAP_KANIKO_MEMORY": "5Gi",
            "IMAGE_BUILD_RESOURCE_COLMAP_KANIKO_CPU": "900m",
        }
        env.update(overrides)
        expected.update(overrides)
    proc = subprocess.run(
        ["bash", str(BUILDER)], env=env, capture_output=True, text=True, timeout=30
    )
    assert proc.returncode == 0, proc.stderr
    assert len(list(capture.glob("*.yaml"))) == 1
    assert json.loads((capture / "0.json").read_text())[:3] == [
        "-n",
        expected["K8S_NAMESPACE"],
        "apply",
    ]
    job = yaml.safe_load((capture / "0.yaml").read_text())
    assert job["spec"]["backoffLimit"] == 2
    assert job["spec"]["activeDeadlineSeconds"] == 9000
    spec = pod_spec_of(job)
    stages = {c["name"]: c for c in spec["initContainers"] + spec["containers"]}
    assert stages["kaniko-build"]["image"] == expected["KANIKO_IMAGE"]
    assert (
        f"--build-arg=COLMAP_BASE_IMAGE={expected['COLMAP_BASE_IMAGE']}"
        in stages["kaniko-build"]["args"]
    )
    assert (
        f"--build-arg=GPU_SOLVER_ARTIFACT_DIR={expected['COLMAP_GPU_ARTIFACT_DIR']}"
        in stages["kaniko-build"]["args"]
    )
    assert stages["fetch-context"]["image"] == expected["K8S_AWS_CLI_IMAGE"]
    for stage in ["extract-context", "stage-context"]:
        assert stages[stage]["image"] == expected["K8S_BUILD_TOOLS_IMAGE"]
    for section in ["requests", "limits"]:
        assert (
            stages["kaniko-build"]["resources"][section]["memory"]
            == (expected["IMAGE_BUILD_RESOURCE_COLMAP_KANIKO_MEMORY"])
        )
        assert (
            stages["kaniko-build"]["resources"][section]["cpu"]
            == (expected["IMAGE_BUILD_RESOURCE_COLMAP_KANIKO_CPU"])
        )
    assert all(
        c["imagePullPolicy"] == "Always" for c in spec["initContainers"] + spec["containers"]
    )
    assert f"/workspace/{tenant}-context" in stages["stage-context"]["args"][0]
    assert f"--context=/workspace/{tenant}-context" in stages["kaniko-build"]["args"]
    # Kaniko pushes the image itself, with the registry secret as its Docker config.
    assert [c["name"] for c in spec["containers"]] == ["kaniko-build"]
    kaniko_env = {v["name"]: v.get("value") for v in stages["kaniko-build"]["env"]}
    assert kaniko_env["DOCKER_CONFIG"] == "/kaniko/.docker"
    assert "--compressed-caching=false" in stages["kaniko-build"]["args"]
    assert "--no-push" not in stages["kaniko-build"]["args"]
    destination = f"{expected['REGISTRY_REPO']}/colmap-runner:{expected['TAG']}"
    assert f"--destination={destination}" in stages["kaniko-build"]["args"]
    assert (
        f"--registry-mirror={expected['KANIKO_REGISTRY_MIRROR']}"
        in stages["kaniko-build"]["args"]
    )
    assert "--image-download-retry=5" in stages["kaniko-build"]["args"]
    assert "--image-fs-extract-retry=5" in stages["kaniko-build"]["args"]
    assert f"export COLMAP_IMAGE={destination}" in proc.stdout
    assert spec["volumes"][0]["secret"]["secretName"] == expected["REGISTRY_SECRET_NAME"]
    s3_secrets = {
        v["valueFrom"]["secretKeyRef"]["name"]
        for v in stages["fetch-context"]["env"]
        if "valueFrom" in v
    }
    assert s3_secrets == {expected["S3_SECRET_NAME"]}
    git_secrets = {
        v["valueFrom"]["secretKeyRef"]["name"]
        for v in stages["git-clone"]["env"]
        if "valueFrom" in v
    }
    assert git_secrets == {expected["GIT_CLONE_SECRET_NAME"]}
    git_env = {v["name"]: v.get("value") for v in stages["git-clone"]["env"]}
    s3_env = {v["name"]: v.get("value") for v in stages["fetch-context"]["env"]}
    assert git_env["GIT_CLONE_URL"] == (expected["GIT_CLONE_URL"] if source == "git" else "")
    assert git_env["GIT_CLONE_REF"] == (expected["GIT_CLONE_REF"] if source == "git" else "")
    assert s3_env["S3_CONTEXT_BUCKET"] == (
        expected["S3_CONTEXT_BUCKET"] if source == "s3" else ""
    )
    assert s3_env["S3_CONTEXT_KEY"] == (
        expected["COLMAP_S3_CONTEXT_KEY"] if source == "s3" else ""
    )

    env.update(BUILD_COLMAP="0", BUILD_TRAIN_BASE="0", BUILD_TRAIN_FINAL="1")
    trainer = subprocess.run(
        ["bash", str(BUILDER)], env=env, capture_output=True, text=True, timeout=30
    )
    assert trainer.returncode == 0, trainer.stderr
    assert len(list(capture.glob("*.yaml"))) == 2
    trainer_job = yaml.safe_load((capture / "1.yaml").read_text())
    trainer_spec = pod_spec_of(trainer_job)
    trainer_stages = {
        c["name"]: c for c in trainer_spec["initContainers"] + trainer_spec["containers"]
    }
    assert (
        f"--build-arg=BASE_TRAIN_IMAGE={expected['BASE_TRAIN_IMAGE']}"
        in trainer_stages["kaniko-build"]["args"]
    )
    for flag in ["--image-download-retry=5", "--image-fs-extract-retry=5"]:
        assert flag in trainer_stages["kaniko-build"]["args"]
    assert f"export TRAIN_BASE_IMAGE={expected['BASE_TRAIN_IMAGE']}" in trainer.stdout
    assert "Track train base build:" not in trainer.stderr


def test_splat_image_missing_profile_fails_before_submission(tmp_path):
    """Report an absent explicit profile before configuration or native work can proceed."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "kubectl", "#!/bin/sh\necho unexpected-native-call >&2\nexit 99\n"
    )
    env = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "PYTHON_BIN": sys.executable,
        "SPLAT_IMAGE_BUILD_CONFIG_PATH": str(tmp_path / "absent.yaml"),
    }
    proc = subprocess.run(
        ["bash", str(BUILDER)], env=env, capture_output=True, text=True, timeout=30
    )
    assert proc.returncode != 0
    assert "Config file not found" in proc.stderr
    assert "unexpected-native-call" not in proc.stderr
