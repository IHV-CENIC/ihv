"""Check caller-owned archive handoffs without cluster or registry operations."""

from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest
from k8s.images.image_push_pipeline import IMAGES

from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("key", ["api", "sorter", "dagster", "frontend", "cvat-server"])
def test_native_builder_uploads_supplied_archive_without_staging(tmp_path, key):
    """Use the exact archive despite absent source trees, and retain caller ownership."""
    image = IMAGES[key]
    root = tmp_path / "checkout"
    for relative in (
        image.builder,
        "k8s/images/k8s_image_build_common.sh",
        "k8s/images/k8s_runtime_images.sh",
        "k8s/images/native-image-catalog.tsv",
        "k8s/jobs/manifest_rendering.sh",
    ):
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    # Source files used during context staging are deliberately absent.
    for relative in (
        "map/k8s/Dockerfile.field-capture",
        "ingestion/deploy/dagster/k8s/Dockerfile.dagster",
        "map/k8s/Dockerfile.frontend",
        "vision/cvat/k8s/Dockerfile.cvat-server",
        "requirements.txt",
        "requirements-dagster.txt",
        "map/frontend/package.json",
        "map/frontend/package-lock.json",
        "map/frontend/nginx.conf",
        "k8s/jobs/build-support-image.job.yaml",
        "splat/k8s/jobs/build-train-image.job.yaml",
    ):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    wait = root / "k8s/jobs/wait_job.sh"
    write_executable(wait, "#!/bin/sh\nexit 99\n")
    upload = root / "k8s/images/upload_buildctx_from_archive.sh"
    upload.write_text('#!/bin/sh\nprintf "%s" "$ARCHIVE_PATH" > "$UPLOAD_RECORD"\nexit 97\n')
    archive = tmp_path / "prepared context.tgz"
    with tarfile.open(archive, "w:gz") as bundle:
        member = tarfile.TarInfo("original-source")
        member.size = 7
        bundle.addfile(member, io.BytesIO(b"content"))
    before = hashlib.sha256(archive.read_bytes()).hexdigest()
    record = tmp_path / "upload-path"
    commands = tmp_path / "bin"
    commands.mkdir()
    kubectl = commands / "kubectl"
    write_executable(kubectl, "#!/bin/sh\nexit 99\n")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = {
        **os.environ,
        **dict(image.environment),
        "PATH": str(commands) + os.pathsep + os.environ["PATH"],
        "TMPDIR": str(scratch),
        "BUILD_CONTEXT_INPUT": str(archive),
        "UPLOAD_RECORD": str(record),
    }
    for variable in (
        "BUILD_CONTEXT_OUTPUT",
        "IHV_IMAGE_BUILD_SNAPSHOT",
        "IHV_IMAGE_BUILD_ROOT",
    ):
        env.pop(variable, None)
    result = subprocess.run(
        ["bash", image.builder], cwd=root, env=env, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 97, result.stderr
    assert Path(record.read_text()) == archive
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == before
    assert not list(scratch.iterdir())
    if (root / "tmp").exists():
        assert not list((root / "tmp").iterdir())


@pytest.mark.parametrize("mode", ["missing", "empty", "directory", "input-and-output"])
def test_prepared_context_rejects_invalid_input(tmp_path, mode):
    """Reject unavailable input and conflicting export mode before upload."""
    archive = tmp_path / "context.tgz"
    if mode == "empty":
        archive.touch()
    elif mode == "directory":
        archive.mkdir()
    elif mode == "input-and-output":
        archive.write_bytes(b"archive")
    env = {**os.environ, "BUILD_CONTEXT_INPUT": str(archive)}
    env.pop("BUILD_CONTEXT_OUTPUT", None)
    if mode == "input-and-output":
        env["BUILD_CONTEXT_OUTPUT"] = str(tmp_path / "output.tgz")
    result = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; k8s_image_require_build_context_input',
            "bash",
            str(ROOT / "k8s/images/k8s_image_build_common.sh"),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "BUILD_CONTEXT_INPUT" in result.stderr
    assert not (tmp_path / "output.tgz").exists()
