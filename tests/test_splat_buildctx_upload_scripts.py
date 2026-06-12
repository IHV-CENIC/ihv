"""Regression tests for the splat build-context upload shell entrypoints."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import copy_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
UPLOAD_SPLAT_BUILDCTX = REPO_ROOT / "splat" / "scripts" / "upload_splat_buildctx.sh"
UPLOAD_BUILDCTX_FROM_ARCHIVE = (
    REPO_ROOT / "splat" / "scripts" / "upload_buildctx_from_archive.sh"
)
SPLAT_COMMON = REPO_ROOT / "splat" / "scripts" / "common.sh"
SPLAT_COMMON_MANIFEST_JOBS = REPO_ROOT / "splat" / "scripts" / "common_manifest_jobs.sh"


def test_upload_splat_buildctx_delegates_to_archive_helper(tmp_path: Path) -> None:
    """Archive the local splat tree once, then hand off to the archive upload helper."""
    temp_repo = tmp_path / "repo"
    scripts_dir = temp_repo / "splat" / "scripts"
    scripts_dir.mkdir(parents=True)
    (temp_repo / "splat" / "marker.txt").write_text("demo\n", encoding="utf-8")

    copy_executable(
        UPLOAD_SPLAT_BUILDCTX,
        scripts_dir / "upload_splat_buildctx.sh",
    )

    delegate_log = tmp_path / "delegate.log"
    helper_stub = scripts_dir / "upload_buildctx_from_archive.sh"
    helper_stub.write_text(
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$ARCHIVE_PATH\" >\"$DELEGATE_LOG\"\n",
        encoding="utf-8",
    )
    helper_stub.chmod(0o755)

    env = os.environ.copy()
    env["DELEGATE_LOG"] = str(delegate_log)

    proc = subprocess.run(
        ["/bin/bash", str(scripts_dir / "upload_splat_buildctx.sh")],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr

    archive_path = Path(delegate_log.read_text(encoding="utf-8").strip())
    assert archive_path == temp_repo / "tmp" / "splat-buildctx.tgz"
    assert archive_path.exists()

    tar_list = subprocess.run(
        ["tar", "-tzf", str(archive_path)],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    assert "splat/marker.txt" in tar_list.stdout.splitlines()


def test_upload_buildctx_local_mode_uses_public_endpoint_for_internal_secret(
    tmp_path: Path,
) -> None:
    """Bypass the upload job and rewrite in-cluster RGW URLs."""
    temp_repo = tmp_path / "repo"
    scripts_dir = temp_repo / "splat" / "scripts"
    scripts_dir.mkdir(parents=True)

    copy_executable(
        UPLOAD_BUILDCTX_FROM_ARCHIVE,
        scripts_dir / "upload_buildctx_from_archive.sh",
    )
    copy_executable(SPLAT_COMMON, scripts_dir / "common.sh")
    copy_executable(SPLAT_COMMON_MANIFEST_JOBS, scripts_dir / "common_manifest_jobs.sh")

    archive_path = tmp_path / "context.tgz"
    archive_path.write_bytes(b"demo")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    aws_log = tmp_path / "aws.log"
    kubectl_log = tmp_path / "kubectl.log"

    (bin_dir / "kubectl").write_text(
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$KUBECTL_LOG\"\n"
        "case \"$*\" in\n"
        "  *AWS_ACCESS_KEY_ID*) printf 'QUtJQQ==' ;;\n"
        "  *AWS_SECRET_ACCESS_KEY*) printf 'U0VDUkVU' ;;\n"
        "  *S3_ENDPOINT_URL*) printf 'aHR0cDovL3Jvb2stY2VwaC1yZ3ctbmF1dGlsdXNzMy5yb29r' ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    (bin_dir / "kubectl").chmod(0o755)

    (bin_dir / "aws").write_text(
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf 'AWS_ACCESS_KEY_ID=%s\\n' \"${AWS_ACCESS_KEY_ID:-}\" >\"$AWS_LOG\"\n"
        "printf 'AWS_SECRET_ACCESS_KEY=%s\\n' \"${AWS_SECRET_ACCESS_KEY:-}\" >>\"$AWS_LOG\"\n"
        "printf '%s\\n' \"$*\" >>\"$AWS_LOG\"\n",
        encoding="utf-8",
    )
    (bin_dir / "aws").chmod(0o755)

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
