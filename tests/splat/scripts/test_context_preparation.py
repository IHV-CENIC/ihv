"""Verify archive dependency closure and scoped context preparation through public scripts."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
PREPARE = ROOT / "splat/scripts/prepare_colmap_buildctx.sh"


@pytest.mark.parametrize("tenant", ["alpha", "beta"])
def test_context_archive_runs_frame_cli_without_checkout(tmp_path, tenant):
    """Retain unrelated staging files and ship all imports required by the runtime CLI."""
    stage = tmp_path / tenant
    stage.mkdir()
    sentinel = stage / "unrelated.txt"
    sentinel.write_text("keep me")
    archive = tmp_path / "archives" / f"{tenant}.tgz"
    profile = tmp_path / "profile.yaml"
    profile.write_text(
        yaml.safe_dump({"env": {"CTX_ROOT": str(stage), "ARCHIVE_PATH": str(archive)}})
    )
    env = {
        **os.environ,
        "PYTHON_BIN": sys.executable,
        "BUILD_CONTEXT_CONFIG_PATH": str(profile),
    }
    for key in ["CTX_ROOT", "ARCHIVE_PATH", "BUILD_CONTEXT_SOURCE_ROOT"]:
        env.pop(key, None)
    result = subprocess.run(["bash", str(PREPARE)], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert sentinel.read_text() == "keep me"
    assert list(stage.iterdir()) == [sentinel]
    unpack = tmp_path / "unpack"
    with tarfile.open(archive) as bundle:
        assert not any(
            part.startswith("._") for member in bundle for part in Path(member.name).parts
        )
        bundle.extractall(unpack, filter="data")
    # Exercise the exact native staging owner against the uploaded archive shape.
    native = tmp_path / "native"
    result = subprocess.run(
        [
            "sh",
            str(unpack / "splat/scripts/stage_colmap_context.sh"),
            str(unpack),
            str(native),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    for instruction in (native / "Dockerfile").read_text().splitlines():
        # A COPY --from line reads a build stage, not the context.
        if instruction.startswith("COPY ") and not instruction.startswith("COPY --from="):
            assert (native / instruction.split()[1]).exists(), instruction
    # Simulate the image package layout. -S removes site packages, including checkout installs.
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "splat").symlink_to(native)
    runtime_env = {"PATH": os.environ["PATH"], "PYTHONPATH": f"{runtime}:{native / 'python'}"}
    result = subprocess.run(
        [sys.executable, "-S", str(native / "scripts/extract_video_frames.py"), "--help"],
        cwd=tmp_path,
        env=runtime_env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "--fps" in result.stdout
    source, destination = tmp_path / "cameras.bin", tmp_path / "staged" / "cameras.bin"
    source.write_bytes(b"verified checkpoint")
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "splat.scripts.colmap_checkpoint_files",
            "stage",
            str(source),
            str(destination),
        ],
        cwd=tmp_path,
        env=runtime_env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout)["bytes"] == source.stat().st_size
    assert destination.read_bytes() == source.read_bytes()

    base, model, delta, restored = (
        tmp_path / name for name in ("base", "model", "delta", "out")
    )
    for source_model in (base, model):
        source_model.mkdir()
        for name in ("cameras.bin", "images.bin", "points3D.bin"):
            (source_model / name).write_bytes(source_model.name.encode())
    command = [sys.executable, "-S", "-m", "splat.scripts.colmap_model_delta"]
    for action, input_path, output in (("create", model, delta), ("restore", delta, restored)):
        subprocess.run(
            [*command, action, str(base), str(input_path), str(output)],
            cwd=tmp_path,
            env=runtime_env,
            capture_output=True,
            text=True,
            check=True,
        )
    assert (restored / "points3D.bin").read_bytes() == b"model"

    approval = tmp_path / "approved-input"
    approval.mkdir()
    base.rename(approval / "model")
    ready = {
        "status": "native_4_2_pinhole_ba_input_qualified",
        "models": {
            path.name: {"sha256": sha256(path.read_bytes()).hexdigest()}
            for path in (approval / "model").iterdir()
        },
    }
    (approval / "ready.json").write_text(json.dumps(ready))
    output = tmp_path / "staged-model"
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "splat.scripts.colmap_ba_input",
            str(approval),
            str(output),
        ],
        cwd=tmp_path,
        env=runtime_env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert set(json.loads(result.stdout)) == set(ready["models"])
    assert (output / "images.bin").read_bytes() == b"base"

    result = subprocess.run(
        [sys.executable, "-S", "-m", "splat.scripts.colmap_ba_restore", "--help"],
        cwd=tmp_path,
        env=runtime_env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--input-root" in result.stdout and "--compute-root" in result.stdout


def test_context_preparation_failure_preserves_archive_and_staging(tmp_path):
    """Do not delete the previous archive or unrelated files when sources are incomplete."""
    stage = tmp_path / "stage"
    stage.mkdir()
    sentinel = stage / "unrelated"
    sentinel.write_text("keep")
    archive = tmp_path / "old.tgz"
    archive.write_bytes(b"previous archive")
    result = subprocess.run(
        ["bash", str(PREPARE)],
        env={
            **os.environ,
            "PYTHON_BIN": sys.executable,
            "CTX_ROOT": str(stage),
            "ARCHIVE_PATH": str(archive),
            "BUILD_CONTEXT_SOURCE_ROOT": str(tmp_path / "missing"),
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert archive.read_bytes() == b"previous archive"
    assert sentinel.read_text() == "keep"
    assert list(stage.iterdir()) == [sentinel]


def test_configured_runtime_cleanup_preserves_other_runs(tmp_path):
    """Keep the existing deletion guard when the work directory changes."""
    work = tmp_path / "work"
    owned = work / "input/source/run-a/images"
    unrelated = work / "input/source/run-b/images"
    for directory in [owned, unrelated]:
        directory.mkdir(parents=True)
        (directory / "keep.jpg").write_text("image")
    result = subprocess.run(
        [
            "bash",
            "-c",
            'set -eu; source "$1"; source "$2"; cleanup_inputs "$3" "$4"',
            "cleanup",
            str(ROOT / "splat/images/splat-trainer/pipeline_common.sh"),
            str(ROOT / "splat/images/splat-trainer/nerfstudio_output_helpers.sh"),
            str(owned),
            str(unrelated),
        ],
        env={**os.environ, "WORK_DIR": str(work), "CLEANUP_INPUTS": "1", "RUN_ID": "run-a"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert not owned.exists()
    assert (unrelated / "keep.jpg").read_text() == "image"
