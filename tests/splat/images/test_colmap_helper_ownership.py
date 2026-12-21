"""Guard direct COLMAP acquisition, preflight, reconstruction, and output ownership."""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile

import numpy


ROOT = Path(__file__).parents[3]
RUNNER_ROOT = ROOT / "splat/images/colmap-runner"
ACQUISITION_HELPERS = RUNNER_ROOT / "colmap_input_acquisition.sh"
PREFLIGHT_HELPERS = RUNNER_ROOT / "colmap_image_preflight.sh"
OUTPUT_HELPERS = RUNNER_ROOT / "colmap_output_helpers.sh"
RECONSTRUCTION_HELPERS = RUNNER_ROOT / "colmap_reconstruction_helpers.sh"
PREPARE_CONTEXT = ROOT / "splat/scripts/prepare_colmap_buildctx.sh"


def test_colmap_helpers_have_disjoint_phase_ownership() -> None:
    """Keep acquisition, preflight, reconstruction, and persistence in direct owners."""

    acquisition_source = ACQUISITION_HELPERS.read_text(encoding="utf-8")
    preflight_source = PREFLIGHT_HELPERS.read_text(encoding="utf-8")
    output_source = OUTPUT_HELPERS.read_text(encoding="utf-8")
    reconstruction_source = RECONSTRUCTION_HELPERS.read_text(encoding="utf-8")

    for function_name in (
        "s3_sync_down",
        "extract_video_frames",
    ):
        assert f"{function_name}()" in acquisition_source
        assert f"{function_name}()" not in preflight_source
        assert f"{function_name}()" not in reconstruction_source
        assert f"{function_name}()" not in output_source
    for function_name in (
        "downscale_images",
        "validate_images",
    ):
        assert f"{function_name}()" in preflight_source
        assert f"{function_name}()" not in acquisition_source
        assert f"{function_name}()" not in reconstruction_source
        assert f"{function_name}()" not in output_source
    for function_name in (
        "configure_colmap_reconstruction",
        "run_colmap_reconstruction",
    ):
        assert f"{function_name}()" in reconstruction_source
        assert f"{function_name}()" not in acquisition_source
        assert f"{function_name}()" not in preflight_source
        assert f"{function_name}()" not in output_source
    for function_name in (
        "write_versions_json",
        "maybe_checkpoint_after_phase",
        "maybe_upload_s3",
        "copy_colmap_outputs",
    ):
        assert f"{function_name}()" in output_source
        assert f"{function_name}()" not in acquisition_source
        assert f"{function_name}()" not in preflight_source
        assert f"{function_name}()" not in reconstruction_source
    assert not (RUNNER_ROOT / "colmap_helpers.sh").exists()
    assert not (RUNNER_ROOT / "colmap_input_helpers.sh").exists()


def test_colmap_runtime_and_build_contexts_stage_all_direct_owners() -> None:
    """Source or copy every owner in each maintained COLMAP image construction path."""

    sources = {
        "runner": RUNNER_ROOT.joinpath("run_colmap.sh").read_text(encoding="utf-8"),
        "dockerfile": RUNNER_ROOT.joinpath("Dockerfile").read_text(encoding="utf-8"),
        "stager": ROOT.joinpath("splat/scripts/stage_colmap_context.sh").read_text(),
    }
    for caller in [PREPARE_CONTEXT, ROOT / "splat/k8s/jobs/build-colmap-image.job.yaml"]:
        assert "stage_colmap_context.sh" in caller.read_text()
    for filename in (
        "colmap_input_acquisition.sh",
        "colmap_image_preflight.sh",
        "colmap_reconstruction_helpers.sh",
        "colmap_output_helpers.sh",
    ):
        assert all(filename in source for source in sources.values())
    assert "pipeline_common.sh" in sources["stager"]
    assert "scripts/extract_video_frames.py" in sources["stager"]
    assert "COPY scripts/ /opt/splat/scripts/" in sources["dockerfile"]
    assert all("colmap_helpers.sh" not in source for source in sources.values())
    assert all("colmap_input_helpers.sh" not in source for source in sources.values())


def test_colmap_context_stages_each_script_module_the_image_runs(tmp_path: Path) -> None:
    """Stage every ``splat.scripts`` module that the Dockerfile or a runner script runs.

    The image build checks each module with ``--help``. On December 21 the build failed,
    because the stager did not copy the new mapping handoff module.
    """

    modules = {
        name
        for path in RUNNER_ROOT.iterdir()
        if path.name == "Dockerfile" or path.suffix == ".sh"
        for name in re.findall(r"python3 -m splat\.scripts\.(\w+)", path.read_text())
    }
    staged = tmp_path / "splat"
    result = subprocess.run(
        ["sh", str(ROOT / "splat/scripts/stage_colmap_context.sh"), str(ROOT), str(staged)],
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert result.returncode == 0, result.stderr
    assert "colmap_mapping_handoff" in modules
    missing = sorted(name for name in modules if not (staged / f"scripts/{name}.py").exists())
    assert missing == []


def test_local_colmap_archive_matches_the_cluster_source_tree_contract(
    tmp_path: Path,
) -> None:
    """Build a minimal archive whose top-level splat tree contains every runtime dependency."""

    context_root = tmp_path / "context"
    archive_path = tmp_path / "context.tgz"
    env = os.environ.copy()
    env.update({"ARCHIVE_PATH": str(archive_path), "CTX_ROOT": str(context_root)})

    result = subprocess.run(
        ["bash", str(PREPARE_CONTEXT)],
        check=False,
        capture_output=True,
        env=env,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    with tarfile.open(archive_path, "r:gz") as archive:
        members = {member.name.rstrip("/") for member in archive.getmembers()}
    assert {
        "splat/configs/colmap.yaml",
        "splat/images/colmap-runner/Dockerfile",
        "splat/images/colmap-runner/colmap_input_acquisition.sh",
        "splat/images/colmap-runner/colmap_image_preflight.sh",
        "splat/images/colmap-runner/colmap_output_helpers.sh",
        "splat/images/colmap-runner/colmap_reconstruction_helpers.sh",
        "splat/images/colmap-runner/run_colmap.sh",
        "splat/images/splat-trainer/pipeline_common.sh",
        "splat/scripts/extract_video_frames.py",
    }.issubset(members)
    assert all("colmap_helpers.sh" not in member for member in members)
    assert all("colmap_input_helpers.sh" not in member for member in members)
    assert all("scripts/python/" not in member for member in members)


def test_colmap_root_delegates_preset_decoding_and_reconstruction_commands() -> None:
    """Leave the public root with input, scratch, skip, and persistence composition."""

    runner = RUNNER_ROOT.joinpath("run_colmap.sh").read_text(encoding="utf-8")
    reconstruction_source = RECONSTRUCTION_HELPERS.read_text(encoding="utf-8")

    assert runner.count("run_colmap_reconstruction") == 1
    assert "run_colmap_reconstruction()" not in runner
    assert "colmap feature_extractor" not in runner
    assert "preset_json" not in runner
    assert reconstruction_source.count("python3 - ") == 1


def test_colmap_archive_restages_and_runs_without_mcp(tmp_path: Path) -> None:
    """Exercise the cluster source archive with only its own declared runtime inputs."""

    archive_path = tmp_path / "context.tgz"
    result = subprocess.run(
        ["bash", str(PREPARE_CONTEXT)],
        env={**os.environ, "ARCHIVE_PATH": str(archive_path), "CTX_ROOT": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    source = tmp_path / "source"
    with tarfile.open(archive_path) as archive:
        assert not any(name.startswith("mcp/") for name in archive.getnames())
        archive.extractall(source, filter="data")
    staged = tmp_path / "runtime/splat"
    restage = subprocess.run(
        [
            "bash",
            str(source / "splat/scripts/stage_colmap_context.sh"),
            str(source),
            str(staged),
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert restage.returncode == 0, restage.stderr
    cli = subprocess.run(
        [sys.executable, "-m", "splat.scripts.extract_video_frames", "--help"],
        cwd=staged.parent,
        env={**os.environ, "PYTHONPATH": str(staged / "python")},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert cli.returncode == 0, cli.stderr
    assert "--frame-indices" in cli.stdout

    geometry_path = Path("ingestion/workflows/splat_geometry.py")
    packaged_geometry = staged / "python" / geometry_path
    assert packaged_geometry.read_bytes() == (ROOT / geometry_path).read_bytes()
    geometry_cli = subprocess.run(
        [sys.executable, "-S", "-m", "ingestion.workflows.splat_geometry", "--help"],
        cwd=staged.parent,
        env={"PATH": os.environ["PATH"], "PYTHONPATH": str(staged / "python")},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert geometry_cli.returncode == 0, geometry_cli.stderr
    assert "model output" in geometry_cli.stdout

    # The image installs NumPy. -S drops site packages, so add back the folder with NumPy.
    # It holds no checkout module, so each stage import must come from the staged context.
    numpy_site = Path(numpy.__file__).parents[1]
    stage_env = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": f"{staged / 'python'}{os.pathsep}{numpy_site}",
    }
    for module, flag in (
        ("splat_guided_matching", "--direction"),
        ("splat_fixed_pose", "--max-rotation-deg"),
        ("splat_holdout_audit", "--name-pattern"),
        ("splat_ground_admission", "--policy"),
        ("splat_ground_phases", "--prepared"),
        ("splat_seed_fill", "--geometry"),
    ):
        stage_cli = subprocess.run(
            [sys.executable, "-S", "-m", f"ingestion.workflows.{module}", "--help"],
            cwd=staged.parent,
            env=stage_env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert stage_cli.returncode == 0, stage_cli.stderr
        assert flag in stage_cli.stdout


def test_colmap_runner_bakes_the_strict_projection_helper(tmp_path: Path) -> None:
    """Compile the projection helper in a separate stage and select it in the runtime image."""

    dockerfile = RUNNER_ROOT.joinpath("Dockerfile").read_text(encoding="utf-8")
    stages = [line for line in dockerfile.splitlines() if line.startswith("FROM ")]
    assert stages == [
        "FROM ${COLMAP_BASE_IMAGE} AS projection-helper",
        "FROM ${COLMAP_BASE_IMAGE}",
    ]
    for line in (
        "COPY images/colmap-runner/build_projection_helper.sh /src/build_projection_helper.sh",
        "COPY python/ingestion/workflows/splat_projection.c /src/splat_projection.c",
        "COPY --from=projection-helper /out/splat_projection.so "
        "/opt/splat/lib/splat_projection.so",
        "ENV SPLAT_PROJECTION_LIBRARY=/opt/splat/lib/splat_projection.so",
    ):
        assert line in dockerfile
    runtime = dockerfile.split("FROM ${COLMAP_BASE_IMAGE}\n", 1)[1]
    assert "splat_projection_abi() == 1" in runtime
    assert "gcc" not in runtime

    staged = tmp_path / "splat"
    result = subprocess.run(
        ["sh", str(ROOT / "splat/scripts/stage_colmap_context.sh"), str(ROOT), str(staged)],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    for staged_path, source_path in (
        (
            "images/colmap-runner/build_projection_helper.sh",
            "splat/images/colmap-runner/build_projection_helper.sh",
        ),
        (
            "python/ingestion/workflows/splat_projection.c",
            "ingestion/workflows/splat_projection.c",
        ),
    ):
        assert (staged / staged_path).read_bytes() == (ROOT / source_path).read_bytes()
