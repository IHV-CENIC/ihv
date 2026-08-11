"""Guard direct COLMAP input, reconstruction, and output ownership."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tarfile


ROOT = Path(__file__).parents[1]
RUNNER_ROOT = ROOT / "splat/images/colmap-runner"
INPUT_HELPERS = RUNNER_ROOT / "colmap_input_helpers.sh"
OUTPUT_HELPERS = RUNNER_ROOT / "colmap_output_helpers.sh"
RECONSTRUCTION_HELPERS = RUNNER_ROOT / "colmap_reconstruction_helpers.sh"
PREPARE_CONTEXT = ROOT / "splat/scripts/prepare_colmap_buildctx.sh"


def test_colmap_helpers_have_disjoint_input_reconstruction_and_output_ownership() -> None:
    """Keep pipeline acquisition, reconstruction, and persistence in direct owners."""

    input_source = INPUT_HELPERS.read_text(encoding="utf-8")
    output_source = OUTPUT_HELPERS.read_text(encoding="utf-8")
    reconstruction_source = RECONSTRUCTION_HELPERS.read_text(encoding="utf-8")

    for function_name in (
        "s3_sync_down",
        "downscale_images",
        "extract_video_frames",
        "validate_images",
    ):
        assert f"{function_name}()" in input_source
        assert f"{function_name}()" not in reconstruction_source
        assert f"{function_name}()" not in output_source
    for function_name in (
        "configure_colmap_reconstruction",
        "run_colmap_reconstruction",
    ):
        assert f"{function_name}()" in reconstruction_source
        assert f"{function_name}()" not in input_source
        assert f"{function_name}()" not in output_source
    for function_name in (
        "write_versions_json",
        "maybe_checkpoint_after_phase",
        "maybe_upload_s3",
        "copy_colmap_outputs",
    ):
        assert f"{function_name}()" in output_source
        assert f"{function_name}()" not in input_source
        assert f"{function_name}()" not in reconstruction_source
    assert not (RUNNER_ROOT / "colmap_helpers.sh").exists()


def test_colmap_runtime_and_build_contexts_stage_all_direct_owners() -> None:
    """Source or copy every owner in each maintained COLMAP image construction path."""

    sources = {
        "runner": RUNNER_ROOT.joinpath("run_colmap.sh").read_text(encoding="utf-8"),
        "dockerfile": RUNNER_ROOT.joinpath("Dockerfile").read_text(encoding="utf-8"),
        "local_context": PREPARE_CONTEXT.read_text(encoding="utf-8"),
        "cluster_context": ROOT.joinpath(
            "splat/k8s/jobs/build-colmap-image.job.yaml"
        ).read_text(encoding="utf-8"),
    }

    for filename in (
        "colmap_input_helpers.sh",
        "colmap_reconstruction_helpers.sh",
        "colmap_output_helpers.sh",
    ):
        assert all(filename in source for source in sources.values())
    assert "pipeline_common.sh" in sources["local_context"]
    for source_name in ("dockerfile", "local_context", "cluster_context"):
        source = sources[source_name]
        assert "scripts/extract_video_frames.py" in source
        assert "scripts/python/extract_video_frames.py" not in source
    assert all("colmap_helpers.sh" not in source for source in sources.values())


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
        "splat/images/colmap-runner/colmap_input_helpers.sh",
        "splat/images/colmap-runner/colmap_output_helpers.sh",
        "splat/images/colmap-runner/colmap_reconstruction_helpers.sh",
        "splat/images/colmap-runner/run_colmap.sh",
        "splat/images/splat-trainer/pipeline_common.sh",
        "splat/scripts/extract_video_frames.py",
    }.issubset(members)
    assert all("colmap_helpers.sh" not in member for member in members)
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
