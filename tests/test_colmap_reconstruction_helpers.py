"""Regression tests for direct COLMAP preset and reconstruction ownership."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER_ROOT = REPO_ROOT / "splat" / "images" / "colmap-runner"
PIPELINE_COMMON = REPO_ROOT / "splat" / "images" / "splat-trainer" / "pipeline_common.sh"
OUTPUT_HELPERS = RUNNER_ROOT / "colmap_output_helpers.sh"
RECONSTRUCTION_HELPERS = RUNNER_ROOT / "colmap_reconstruction_helpers.sh"
COLMAP_ENV_NAMES = (
    "COLMAP_CONFIG_PATH",
    "COLMAP_IMAGE",
    "COLMAP_MATCHING",
    "COLMAP_PRESET",
    "COLMAP_SFM_MODE",
    "RUN_UNDISTORT",
)


def write_preset(path: Path) -> None:
    """Write one deterministic CPU-only COLMAP preset for shell tests."""

    path.write_text(
        """presets:
  test:
    matching: sequential
    sift_max_image_size: 1234
    sift_max_num_features: 2345
    sift_max_num_matches: 3456
    sift_num_threads: 2
    match_num_threads: 3
    sift_use_gpu: false
    match_use_gpu: false
    single_camera: false
    camera_model: SIMPLE_RADIAL
""",
        encoding="utf-8",
    )


def run_reconstruction_shell(
    script: str,
    *,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a shell snippet with all COLMAP reconstruction dependencies loaded."""

    runtime_env = os.environ.copy()
    for name in COLMAP_ENV_NAMES:
        runtime_env.pop(name, None)
    runtime_env.update(env or {})
    runtime_env["PATH"] = f"{REPO_ROOT / '.venv/bin'}:{runtime_env['PATH']}"
    command = "\n".join(
        (
            "set -euo pipefail",
            f"source '{PIPELINE_COMMON}'",
            f"source '{OUTPUT_HELPERS}'",
            f"source '{RECONSTRUCTION_HELPERS}'",
            script,
        )
    )
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", command],
        check=False,
        capture_output=True,
        text=True,
        env=runtime_env,
    )


def test_configure_colmap_reconstruction_decodes_all_settings_once(tmp_path: Path) -> None:
    """Resolve preset scalars plus valid matching and mapper overrides in one owner."""

    config_path = tmp_path / "colmap.yaml"
    write_preset(config_path)
    proc = run_reconstruction_shell(
        "configure_colmap_reconstruction\n"
        "printf '%s\\n' "
        '"$COLMAP_RECONSTRUCTION_MATCHING" "$COLMAP_RECONSTRUCTION_SFM_MODE" '
        '"$COLMAP_RECONSTRUCTION_SIFT_MAX_IMAGE_SIZE" '
        '"$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_FEATURES" '
        '"$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_MATCHES" '
        '"$COLMAP_RECONSTRUCTION_SINGLE_CAMERA" '
        '"$COLMAP_RECONSTRUCTION_CAMERA_MODEL" '
        '"$COLMAP_RECONSTRUCTION_SIFT_USE_GPU" '
        '"$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" '
        '"$COLMAP_RECONSTRUCTION_SIFT_NUM_THREADS" '
        '"$COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS"\n',
        env={
            "COLMAP_CONFIG_PATH": str(config_path),
            "COLMAP_PRESET": "test",
            "COLMAP_MATCHING": "exhaustive",
            "COLMAP_SFM_MODE": "global",
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "exhaustive",
        "global",
        "1234",
        "2345",
        "3456",
        "false",
        "SIMPLE_RADIAL",
        "0",
        "0",
        "2",
        "3",
    ]


def test_reconstruction_owner_runs_incremental_phases_in_order(tmp_path: Path) -> None:
    """Execute feature, sequential-match, and incremental mapper phases in order."""

    config_path = tmp_path / "colmap.yaml"
    command_log = tmp_path / "commands.log"
    images_dir = tmp_path / "images"
    colmap_root = tmp_path / "colmap"
    images_dir.mkdir()
    write_preset(config_path)
    proc = run_reconstruction_shell(
        "colmap() {\n"
        '  if [[ "$1" == "--version" ]]; then printf \'COLMAP test\\n\'; return; fi\n'
        '  printf \'%s\\n\' "$1" >>"$COMMAND_LOG"\n'
        "}\n"
        "tee() { command cat; }\n"
        "timing_log() { :; }\n"
        "maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_reconstruction '{colmap_root / 'database.db'}' "
        f"'{images_dir}' '{colmap_root}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config_path),
            "COLMAP_PRESET": "test",
            "COMMAND_LOG": str(command_log),
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert command_log.read_text(encoding="utf-8").splitlines() == [
        "feature_extractor",
        "sequential_matcher",
        "mapper",
    ]


def test_reconstruction_owner_runs_global_exhaustive_and_undistort_phases(
    tmp_path: Path,
) -> None:
    """Honor explicit exhaustive/global policy and finish with optional undistortion."""

    config_path = tmp_path / "colmap.yaml"
    command_log = tmp_path / "commands.log"
    images_dir = tmp_path / "images"
    colmap_root = tmp_path / "colmap"
    model_dir = colmap_root / "sparse" / "7"
    images_dir.mkdir()
    model_dir.mkdir(parents=True)
    write_preset(config_path)
    database_path = colmap_root / "database.db"
    database_path.write_bytes(b"database")
    proc = run_reconstruction_shell(
        "colmap() {\n"
        '  if [[ "$1" == "--version" ]]; then printf \'COLMAP test\\n\'; return; fi\n'
        '  printf \'%s\\n\' "$1" >>"$COMMAND_LOG"\n'
        "}\n"
        "tee() { command cat; }\n"
        "timing_log() { :; }\n"
        "maybe_checkpoint_after_phase() { :; }\n"
        "find_first_colmap_model_dir() { printf '%s/7\\n' \"$1\"; }\n"
        f"run_colmap_reconstruction '{database_path}' '{images_dir}' '{colmap_root}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config_path),
            "COLMAP_PRESET": "test",
            "COLMAP_MATCHING": "exhaustive",
            "COLMAP_SFM_MODE": "global",
            "RUN_UNDISTORT": "1",
            "COMMAND_LOG": str(command_log),
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert command_log.read_text(encoding="utf-8").splitlines() == [
        "feature_extractor",
        "exhaustive_matcher",
        "view_graph_calibrator",
        "global_mapper",
        "image_undistorter",
    ]
    assert (colmap_root / "database_global.db").read_bytes() == b"database"
