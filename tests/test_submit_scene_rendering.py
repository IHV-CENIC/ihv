"""Regression tests for submit_scene.sh manifest rendering helpers."""

from __future__ import annotations

import os
import subprocess
import textwrap
from pathlib import Path

import pytest
import yaml

from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
SUBMIT_SCENE = REPO_ROOT / "splat" / "scripts" / "submit_scene.sh"
COLMAP_TEMPLATE = REPO_ROOT / "splat" / "k8s" / "jobs" / "colmap-sfm.job.yaml"
TRAIN_TEMPLATE = REPO_ROOT / "splat" / "k8s" / "jobs" / "train-3dgs.job.yaml"
RUNNER_TEMPLATE = REPO_ROOT / "splat" / "k8s" / "jobs" / "scene-runner.job.yaml"
UPLOAD_TEMPLATE = REPO_ROOT / "splat/k8s/jobs/upload-buildctx.job.yaml"


def render_submit_scene_templates(
    tmp_path: Path, build_context_profile: Path | None = None
) -> tuple[str, str, str]:
    """Render local and server submit_scene templates through the live shell helpers."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(fake_bin / "kubectl", "#!/bin/bash\nexit 0\n")

    serviceaccount_dir = tmp_path / "serviceaccount"
    serviceaccount_dir.mkdir()
    (serviceaccount_dir / "namespace").write_text("demo-ns\n", encoding="utf-8")

    scene_config = tmp_path / "scene.yaml"
    scene_config.write_text("env: {}\n", encoding="utf-8")
    storage_config = tmp_path / "storage.yaml"
    storage_config.write_text("{}\n", encoding="utf-8")

    train_output = tmp_path / "train.yaml"
    colmap_output = tmp_path / "colmap.yaml"
    runner_output = tmp_path / "runner.yaml"
    prefix_file = REPO_ROOT / "splat" / "scripts" / f".submit_scene_prefix_{tmp_path.name}.sh"

    command = textwrap.dedent(
        f"""
        set -euo pipefail
        trap 'rm -f "{prefix_file}"' EXIT
        sed '/^tmpdir=/,$d' "{SUBMIT_SCENE}" >"{prefix_file}"
        source "{prefix_file}"
        render_scene_manifest_for_mode local "{TRAIN_TEMPLATE}" >"{train_output}"
        render_scene_manifest_for_mode local "{COLMAP_TEMPLATE}" >"{colmap_output}"
        render_scene_manifest_for_mode server "{RUNNER_TEMPLATE}" >"{runner_output}"
        context_template="{UPLOAD_TEMPLATE}"
        context_local="{tmp_path}/context-local.yaml"
        context_server="{tmp_path}/context-server.yaml"
        render_scene_manifest_for_mode local "$context_template" >"$context_local"
        render_scene_manifest_for_mode server "$context_template" >"$context_server"
        """
    ).strip()

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}:/usr/bin:/bin",
            "KUBERNETES_SERVICEACCOUNT_DIR": str(serviceaccount_dir),
            "SCENE_CONFIG_PATH": str(scene_config),
            "STORAGE_CONFIG_PATH": str(storage_config),
            "K8S_NAMESPACE": "demo-ns",
            "PVC_NAME": "demo-pvc",
            "SCENE_ID": "demo-scene",
            "RUN_ID": "run-42",
            "S3_BUCKET": "demo-bucket",
            "S3_PREFIX_IN": "inputs/source/",
            "S3_PREFIX_OUT": "outputs/demo-scene/run-42/",
            "S3_SECRET_NAME": "s3-secret",
            "COLMAP_IMAGE": "ghcr.io/example/colmap:latest",
            "TRAIN_IMAGE": "ghcr.io/example/train:latest",
            "COLMAP_PRESET": "sequential",
            "COLMAP_MATCHING": "exhaustive",
            "S3_SYNC_INCLUDE": "*.JPG&keep|*.png",
            "S3_SYNC_EXCLUDE": "*.SRT|*.log&",
            "IMAGE_PULL_SECRET_NAME": "registry-creds",
            "TRAIN_UPLOAD_S3": "0",
            "NS_PROCESS_ARGS": "--downscale alpha&beta|gamma",
            "NS_TRAIN_ARGS": "--pipeline foo&bar|baz",
            "KUBECTL_IMAGE": "bitnami/kubectl:1.31.0",
        }
    )

    if build_context_profile is not None:
        env["BUILD_CONTEXT_CONFIG_PATH"] = str(build_context_profile)

    proc = subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", command],
        check=False,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert train_output.exists(), f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert colmap_output.exists(), f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert runner_output.exists(), f"stdout={proc.stdout}\nstderr={proc.stderr}"
    return (
        train_output.read_text(encoding="utf-8"),
        colmap_output.read_text(encoding="utf-8"),
        runner_output.read_text(encoding="utf-8"),
    )


def test_submit_scene_rendering_keeps_local_and_server_placeholders_in_sync(
    tmp_path: Path,
) -> None:
    """Render both mode-specific template paths and preserve escaped placeholder values."""
    train_output, colmap_output, runner_output = render_submit_scene_templates(tmp_path)

    assert "image: ghcr.io/example/train:latest" in train_output
    assert "name: registry-creds" in train_output
    assert 'value: "0"' in train_output
    assert 'value: "--downscale alpha&beta|gamma"' in train_output
    assert 'value: "--pipeline foo&bar|baz"' in train_output
    assert "__TRAIN_UPLOAD_S3__" not in train_output
    assert "__NS_PROCESS_ARGS__" not in train_output
    assert "__NS_TRAIN_ARGS__" not in train_output

    assert 'value: "*.JPG&keep|*.png"' in colmap_output
    assert 'value: "*.SRT|*.log&"' in colmap_output
    assert "__S3_SYNC_INCLUDE__" not in colmap_output
    assert "__S3_SYNC_EXCLUDE__" not in colmap_output

    assert "image: bitnami/kubectl:1.31.0" in runner_output
    assert 'value: "demo-ns"' in runner_output
    assert "__KUBECTL_IMAGE__" not in runner_output
    assert "__K8S_NAMESPACE__" not in runner_output


@pytest.mark.parametrize("tenant", ["alpha", "beta"])
def test_scene_context_upload_uses_profile_in_both_modes(tmp_path: Path, tenant: str) -> None:
    """Render the same configured upload identity and resources for local and server paths."""
    profile = tmp_path / "context-profile.yaml"
    profile.write_text(
        yaml.safe_dump(
            {
                "env": {
                    "BUILD_CONTEXT_JOB_NAME": f"{tenant}-context",
                    "BUILD_CONTEXT_CONFIGMAP_NAME": f"{tenant}-archive",
                    "BUILD_CONTEXT_UPLOAD_IMAGE": f"example.invalid/{tenant}/upload:test",
                    "BUILD_CONTEXT_UPLOAD_CPU": "100m",
                    "BUILD_CONTEXT_UPLOAD_MEMORY": "128Mi",
                    "BUILD_CONTEXT_MOUNT_PATH": "/staged",
                    "BUILD_CONTEXT_ARCHIVE_KEY": "bundle.tgz",
                }
            }
        )
    )
    render_submit_scene_templates(tmp_path, profile)
    local = yaml.safe_load((tmp_path / "context-local.yaml").read_text())
    server = yaml.safe_load((tmp_path / "context-server.yaml").read_text())
    assert local == server
    assert local["metadata"]["name"] == f"{tenant}-context"
    assert "__" not in (tmp_path / "context-local.yaml").read_text()
    pod = local["spec"]["template"]["spec"]
    assert pod["volumes"][0]["configMap"]["name"] == f"{tenant}-archive"
    container = pod["containers"][0]
    assert container["image"] == f"example.invalid/{tenant}/upload:test"
    assert container["resources"] == {
        "requests": {"cpu": "100m", "memory": "128Mi"},
        "limits": {"cpu": "100m", "memory": "128Mi"},
    }
    assert {item["name"]: item["value"] for item in container["env"]}[
        "BUILD_CONTEXT_ARCHIVE_PATH"
    ] == "/staged/bundle.tgz"
