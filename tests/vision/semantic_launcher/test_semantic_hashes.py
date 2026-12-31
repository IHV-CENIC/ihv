"""Verify launcher digests and their actual staged runtime dependency."""

import hashlib
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from vision.cvat.semantic_launcher import candidates, media, storage
from tests.support.shell_script_test_support import write_executable


@pytest.mark.parametrize("payload", [b"", b"binary\x00data", bytes(range(256)) * 20_000])
def test_launcher_file_digests_preserve_exact_bytes(tmp_path, monkeypatch, payload):
    """Preserve empty, binary, and multi-chunk file digests without whole-file reads."""
    path = tmp_path / "artifact"
    path.write_bytes(payload)

    def reject_read_bytes(_path):
        """Prevent an accidental whole-file hashing path."""
        pytest.fail("file digests must use streams")

    monkeypatch.setattr(Path, "read_bytes", reject_read_bytes)
    expected = hashlib.sha256(payload).hexdigest()
    assert candidates.sha256_file(path) == expected
    assert media.sha256_file(path) == expected


def test_launcher_digest_propagates_missing_file(tmp_path):
    """Retain file read failures and remove the replaced storage interface."""
    assert not hasattr(storage, "sha256")
    for digest in (candidates.sha256_file, media.sha256_file):
        with pytest.raises(FileNotFoundError):
            digest(tmp_path / "absent")


@pytest.mark.parametrize("component", ["semantic-launcher", "yolo26"])
def test_real_build_context_packages_shared_digest_owner(tmp_path, component):
    """Stage the real context and stop at tar before upload or cluster operations."""
    executable_dir = tmp_path / "bin"
    executable_dir.mkdir()
    archive = tmp_path / "context.tgz"
    tar = shutil.which("tar")
    assert tar
    # The archive follows the short option that ends in ``f``, such as ``-czf``. Options
    # such as ``--exclude`` can come before it, so its position is not fixed.
    write_executable(
        executable_dir / "tar",
        "#!/bin/sh\nset -eu\n"
        + shlex.quote(tar)
        + ' "$@"\nprevious=\nfor argument do\n'
        + '  case "$previous" in --*) ;; -*f) archive=$argument ;; esac\n'
        + '  previous=$argument\ndone\ncp "$archive" "$HASH_TEST_CONTEXT"\nexit 73\n',
    )
    write_executable(executable_dir / "kubectl", "#!/bin/sh\nexit 99\n")
    result = subprocess.run(
        ["bash", "vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh"],
        env={
            **os.environ,
            "CVAT_COMPONENT": component,
            "HASH_TEST_CONTEXT": str(archive),
            "PATH": str(executable_dir) + os.pathsep + os.environ["PATH"],
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 73, result.stderr
    payload = tmp_path / "payload"
    with tarfile.open(archive) as bundle:
        names = {name.removeprefix("./") for name in bundle.getnames()}
        assert {"common/config/__init__.py", "common/io/file_hashes.py"} <= names
        assert not any("__pycache__" in name or name.endswith(".pyc") for name in names)
        bundle.extractall(payload, filter="data")
    dockerfile = (
        payload
        / "vision/cvat/k8s"
        / (
            "Dockerfile.cvat-semantic-launcher"
            if component == "semantic-launcher"
            else "Dockerfile.cvat-yolo26-shim"
        )
    )
    assert (
        "COPY common/io/file_hashes.py /app/common/io/file_hashes.py" in dockerfile.read_text()
    )
    if component == "semantic-launcher":
        assert "RUN ln -s cvat/semantic_launcher /app/vision/semantic_launcher" in (
            dockerfile.read_text()
        )
        (payload / "vision/semantic_launcher").symlink_to("cvat/semantic_launcher")
        worker = Path("vision/scripts/sam3_dense_semantic_i360_p.py")
        assert (payload / worker).read_bytes() == worker.read_bytes()
        assert f"COPY {worker} /app/semantic-worker/worker.py" in dockerfile.read_text()
        imported = subprocess.run(
            [
                sys.executable,
                "-c",
                "from pathlib import Path; from common.io.file_hashes import sha256_file; "
                "from vision.cvat.semantic_launcher import candidates, media, postprocess; "
                "assert candidates.sha256_file is media.sha256_file is sha256_file; "
                "assert postprocess.import_review; "
                "from vision.semantic_launcher import media as run_media; "
                "from vision.semantic_launcher import postprocess as run_postprocess; "
                "assert Path(run_media.__file__).samefile(media.__file__); "
                "assert Path(run_postprocess.__file__).samefile(postprocess.__file__); "
                "from common.s3.client import is_missing_object_error; "
                "owner = Path(is_missing_object_error.__code__.co_filename); "
                "assert owner.is_relative_to(Path.cwd()); "
                "assert Path(sha256_file.__code__.co_filename).is_relative_to(Path.cwd())",
            ],
            cwd=payload,
            env={**os.environ, "PYTHONPATH": str(payload)},
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert imported.returncode == 0, imported.stderr
