"""Regression tests for the canonical Splat build-context archive uploader."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.support.shell_script_test_support import copy_executable, write_executable


REPO_ROOT = Path(__file__).resolve().parents[2]
RETIRED_UPLOAD_SPLAT_BUILDCTX = REPO_ROOT / "splat" / "scripts" / "upload_splat_buildctx.sh"
UPLOAD_BUILDCTX_FROM_ARCHIVE = (
    REPO_ROOT / "splat" / "scripts" / "upload_buildctx_from_archive.sh"
)
SPLAT_SCENE_IDENTITY = REPO_ROOT / "splat" / "scripts" / "scene_identity.sh"
SPLAT_KUBECTL_RUNTIME = REPO_ROOT / "splat" / "scripts" / "kubectl_runtime.sh"
SPLAT_MANIFEST_RENDERING = REPO_ROOT / "splat" / "scripts" / "manifest_rendering.sh"
SPLAT_KUBERNETES_MANIFEST_JOBS = (
    REPO_ROOT / "splat" / "scripts" / "kubernetes_manifest_jobs.sh"
)


def test_upload_splat_buildctx_facade_stays_absent() -> None:
    """Keep current Splat archives on the caller-owned canonical upload command."""

    assert not RETIRED_UPLOAD_SPLAT_BUILDCTX.exists()


@pytest.mark.parametrize("custom_profile", [False, True])
@pytest.mark.parametrize("busybox_flags", [False, True])
def test_upload_buildctx_local_mode_uses_public_endpoint_for_internal_secret(
    tmp_path: Path,
    busybox_flags: bool,
    custom_profile: bool,
) -> None:
    """Bypass the upload job and rewrite in-cluster RGW URLs."""
    temp_repo = tmp_path / "repo"
    scripts_dir = temp_repo / "splat" / "scripts"
    scripts_dir.mkdir(parents=True)

    copy_executable(
        UPLOAD_BUILDCTX_FROM_ARCHIVE,
        scripts_dir / "upload_buildctx_from_archive.sh",
    )
    copy_executable(SPLAT_SCENE_IDENTITY, scripts_dir / "scene_identity.sh")
    copy_executable(SPLAT_KUBECTL_RUNTIME, scripts_dir / "kubectl_runtime.sh")
    copy_executable(SPLAT_MANIFEST_RENDERING, scripts_dir / "manifest_rendering.sh")
    copy_executable(
        SPLAT_KUBERNETES_MANIFEST_JOBS,
        scripts_dir / "kubernetes_manifest_jobs.sh",
    )

    copy_executable(
        REPO_ROOT / "splat/scripts/load_yaml_env.sh", scripts_dir / "load_yaml_env.sh"
    )
    config_dir = temp_repo / "splat/configs"
    config_dir.mkdir()
    for filename in ("build_context.yaml", "build_context_archive.yaml"):
        (config_dir / filename).write_bytes(
            (REPO_ROOT / "splat/configs" / filename).read_bytes()
        )

    archive_path = tmp_path / "context.tgz"
    archive_path.write_bytes(b"demo")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    aws_log = tmp_path / "aws.log"
    kubectl_log = tmp_path / "kubectl.log"

    if busybox_flags:
        write_executable(
            bin_dir / "base64",
            f"#!{sys.executable}\n"
            "import base64, sys\n"
            "if sys.argv[1:] != ['-d']:\n"
            "    raise SystemExit(2)\n"
            "sys.stdout.buffer.write(base64.b64decode(sys.stdin.buffer.read()))\n",
        )

    write_executable(
        bin_dir / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'printf \'%s\\n\' "$*" >>"$KUBECTL_LOG"\n'
        'case "$*" in\n'
        "  *AWS_ACCESS_KEY_ID*) printf 'QUtJQQ==' ;;\n"
        "  *AWS_SECRET_ACCESS_KEY*) printf 'U0VDUkVU' ;;\n"
        "  *S3_ENDPOINT_URL*) printf 'aHR0cDovL3Jvb2stY2VwaC1yZ3ctbmF1dGlsdXNzMy5yb29r' ;;\n"
        "esac\n",
    )

    write_executable(
        bin_dir / "aws",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'printf \'AWS_ACCESS_KEY_ID=%s\\n\' "${AWS_ACCESS_KEY_ID:-}" >"$AWS_LOG"\n'
        'printf \'AWS_SECRET_ACCESS_KEY=%s\\n\' "${AWS_SECRET_ACCESS_KEY:-}" >>"$AWS_LOG"\n'
        'printf \'%s\\n\' "$*" >>"$AWS_LOG"\n'
        'printf \'AWS_DEFAULT_REGION=%s\\n\' "$AWS_DEFAULT_REGION" >>"$AWS_LOG"\n'
        'cat "$AWS_CONFIG_FILE" >>"$AWS_LOG"\n',
    )

    env = os.environ.copy()
    env.update(
        {
            "ARCHIVE_PATH": str(archive_path),
            "AWS_LOG": str(aws_log),
            "PYTHON_BIN": sys.executable,
            "BUILD_CONTEXT_UPLOAD_MODE": "local",
            "K8S_NAMESPACE": "ihv-cenic",
            "KUBECTL_LOG": str(kubectl_log),
            "PATH": f"{bin_dir}:{env['PATH']}",
            "S3_CONTEXT_BUCKET": "ihv-cenic",
            "S3_CONTEXT_KEY": "buildctx/demo.tgz",
            "S3_SECRET_NAME": "s3-credentials",
        }
    )
    env.pop("AWS_ACCESS_KEY_ID", None)
    env.pop("AWS_SECRET_ACCESS_KEY", None)
    env.pop("S3_ENDPOINT_URL", None)
    env.pop("AWS_DEFAULT_REGION", None)
    if custom_profile:
        profile = tmp_path / "local-profile.yaml"
        profile.write_text(
            yaml.safe_dump(
                {
                    "env": {
                        "LOCAL_S3_ENDPOINT_URL": "https://tenant.example.invalid",
                        "AWS_DEFAULT_REGION": "eu-central-1",
                        "BUILD_CONTEXT_MULTIPART_THRESHOLD": "128MB",
                        "BUILD_CONTEXT_MULTIPART_CHUNKSIZE": "64MB",
                    }
                }
            )
        )
        env["BUILD_CONTEXT_CONFIG_PATH"] = str(profile)

    proc = subprocess.run(
        ["/bin/bash", str(scripts_dir / "upload_buildctx_from_archive.sh")],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert "Uploaded" in proc.stdout

    kubectl_calls = kubectl_log.read_text(encoding="utf-8")
    assert "get secret s3-credentials" in kubectl_calls
    assert "create configmap" not in kubectl_calls

    aws_call = aws_log.read_text(encoding="utf-8")
    assert "AWS_ACCESS_KEY_ID=AKIA" in aws_call
    assert "AWS_SECRET_ACCESS_KEY=SECRET" in aws_call
    endpoint = (
        "https://tenant.example.invalid"
        if custom_profile
        else "https://s3-west.nrp-nautilus.io"
    )
    assert f"--endpoint-url {endpoint}" in aws_call
    assert (
        f"AWS_DEFAULT_REGION={'eu-central-1' if custom_profile else 'us-east-1'}" in aws_call
    )
    assert f"multipart_threshold = {'128MB' if custom_profile else '1GB'}" in aws_call
    assert f"multipart_chunksize = {'64MB' if custom_profile else '256MB'}" in aws_call
    assert f"{archive_path} s3://ihv-cenic/buildctx/demo.tgz" in aws_call


@pytest.mark.parametrize("scenario", ["profile", "legacy", "wait-failure"])
@pytest.mark.parametrize("tenant", ["alpha", "beta"])
@pytest.mark.parametrize("upload_mode", ["k8s", "auto"])
def test_upload_buildctx_job_uses_isolated_configuration(
    tmp_path: Path, tenant: str, upload_mode: str, scenario: str
) -> None:
    """Create the selected Job, stream the archive to it, then wait for and log the Job."""
    temp_repo = tmp_path / "repo"
    scripts_dir = temp_repo / "splat/scripts"
    scripts_dir.mkdir(parents=True)
    for name in (
        "upload_buildctx_from_archive.sh",
        "kubectl_runtime.sh",
        "manifest_rendering.sh",
        "kubernetes_manifest_jobs.sh",
        "load_yaml_env.sh",
    ):
        copy_executable(REPO_ROOT / "splat/scripts" / name, scripts_dir / name)
    for name in (
        "configs/build_context.yaml",
        "configs/build_context_archive.yaml",
        "k8s/jobs/upload-buildctx.job.yaml",
    ):
        target = temp_repo / "splat" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((REPO_ROOT / "splat" / name).read_bytes())
    archive = tmp_path / "payload.tgz"
    archive.write_bytes(b"synthetic build context")
    log = tmp_path / "kubectl.jsonl"
    manifest = tmp_path / "manifest.yaml"
    attached = tmp_path / "attached.tgz"
    profile = tmp_path / "profile.yaml"
    profile.write_text(
        yaml.safe_dump(
            {
                "env": {
                    "K8S_NAMESPACE": f"{tenant}-namespace",
                    "S3_CONTEXT_BUCKET": f"{tenant}-bucket",
                    "S3_CONTEXT_KEY": f"contexts/{tenant}.tgz",
                    "S3_SECRET_NAME": f"{tenant}-s3",
                    "BUILD_CONTEXT_JOB_NAME": f"{tenant}-upload",
                    "BUILD_CONTEXT_UPLOAD_IMAGE": f"example.invalid/{tenant}/aws:review",
                    "BUILD_CONTEXT_UPLOAD_CPU": "100m",
                    "BUILD_CONTEXT_UPLOAD_MEMORY": "128Mi",
                    "BUILD_CONTEXT_UPLOAD_TIMEOUT": "47s",
                }
            }
        )
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    write_executable(
        bin_dir / "kubectl",
        f"#!{sys.executable}\n"
        "import json,os,sys\n"
        "from pathlib import Path\n"
        "args=sys.argv[1:]\n"
        "with Path(os.environ['KUBECTL_LOG']).open('a') as log:\n"
        "    log.write(json.dumps(args)+'\\n')\n"
        "if 'create' in args:\n"
        "    Path(os.environ['MANIFEST']).write_text(sys.stdin.read())\n"
        "elif 'attach' in args:\n"
        "    Path(os.environ['ATTACHED']).write_bytes(sys.stdin.buffer.read())\n"
        "elif 'wait' in args:\n"
        "    raise SystemExit(int(os.environ.get('WAIT_EXIT', '0')))\n"
        "elif 'logs' in args:\n"
        "    print('upload complete')\n",
    )
    write_executable(bin_dir / "aws", "#!/bin/sh\nexit 9\n")
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("BUILD_CONTEXT_")
    }
    for key in (
        "K8S_NAMESPACE",
        "S3_SECRET_NAME",
        "S3_CONTEXT_BUCKET",
        "S3_CONTEXT_KEY",
        "JOB_NAME",
    ):
        env.pop(key, None)
    env.update(
        ARCHIVE_PATH=str(archive),
        BUILD_CONTEXT_CONFIG_PATH=str(profile),
        BUILD_CONTEXT_UPLOAD_MODE=upload_mode,
        PYTHON_BIN=sys.executable,
        PATH=f"{bin_dir}:{env['PATH']}",
        KUBECTL_LOG=str(log),
        MANIFEST=str(manifest),
        ATTACHED=str(attached),
        AWS_ACCESS_KEY_ID="synthetic-key",
        AWS_SECRET_ACCESS_KEY="synthetic-secret",
        S3_ENDPOINT_URL="https://example.invalid",
    )
    job_name = f"{tenant}-upload"
    if scenario == "legacy":
        job_name = f"{tenant}-legacy-upload"
        env.update(JOB_NAME=job_name)
    if scenario == "wait-failure":
        env["WAIT_EXIT"] = "7"
    proc = subprocess.run(
        ["bash", str(scripts_dir / "upload_buildctx_from_archive.sh")],
        cwd=temp_repo,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == (7 if scenario == "wait-failure" else 0), proc.stderr
    job = yaml.safe_load(manifest.read_text())
    pod = job["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert job["metadata"]["name"] == job_name
    assert pod["volumes"] == [{"name": "context", "emptyDir": {"sizeLimit": "1Gi"}}]
    assert container["stdin"] is True and container["stdinOnce"] is True
    assert container["image"] == f"example.invalid/{tenant}/aws:review"
    assert container["resources"] == {
        "requests": {"cpu": "100m", "memory": "128Mi"},
        "limits": {"cpu": "100m", "memory": "128Mi"},
    }
    assert container["envFrom"][0]["secretRef"]["name"] == f"{tenant}-s3"
    values = {item["name"]: item["value"] for item in container["env"]}
    assert values["S3_CONTEXT_BUCKET"] == f"{tenant}-bucket"
    assert values["S3_CONTEXT_KEY"] == f"contexts/{tenant}.tgz"
    assert values["BUILD_CONTEXT_SHA256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
    namespace = ["-n", f"{tenant}-namespace"]
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert all(call[:2] == namespace for call in calls)
    assert not any("apply" in call or "configmap" in call for call in calls)
    issued = {
        verb: [call for call in calls if verb in call]
        for verb in ("delete", "wait", "attach", "logs")
    }
    ready = [*namespace, "wait", "--for=jsonpath={.status.ready}=1", "--timeout=47s"]
    complete = [*namespace, "wait", "--for=condition=complete", "--timeout=47s"]
    if scenario == "wait-failure":
        # A Job that never received its archive is removed before it reaches its deadline.
        assert issued == {
            "delete": [[*namespace, "delete", "job", job_name, "--wait=false"]],
            "wait": [[*ready, f"job/{job_name}"]],
            "attach": [],
            "logs": [],
        }
        assert not attached.exists()
        assert "Uploaded " not in proc.stdout
    else:
        assert issued == {
            "delete": [],
            "wait": [[*ready, f"job/{job_name}"], [*complete, f"job/{job_name}"]],
            "attach": [[*namespace, "attach", "-i", f"job/{job_name}", "-c", "upload"]],
            "logs": [[*namespace, "logs", f"job/{job_name}", "--tail=50"]],
        }
        assert attached.read_bytes() == archive.read_bytes()
        assert "Uploaded " in proc.stdout
    assert ("Falling back" in proc.stderr) == (upload_mode == "auto")
