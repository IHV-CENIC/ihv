"""Regression tests for the canonical Splat build-context archive uploader."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from shell_script_test_support import copy_executable, write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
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


@pytest.mark.parametrize("busybox_flags", [False, True])
def test_upload_buildctx_local_mode_uses_public_endpoint_for_internal_secret(
    tmp_path: Path,
    busybox_flags: bool,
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
        'printf \'%s\\n\' "$*" >>"$AWS_LOG"\n',
    )

    env = os.environ.copy()
    env.update(
        {
            "ARCHIVE_PATH": str(archive_path),
            "AWS_LOG": str(aws_log),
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
    assert "--endpoint-url https://s3-west.nrp-nautilus.io" in aws_call
    assert f"{archive_path} s3://ihv-cenic/buildctx/demo.tgz" in aws_call
