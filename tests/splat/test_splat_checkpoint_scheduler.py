"""Regression tests for the shared splat checkpoint scheduler."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PIPELINE_COMMON = REPO_ROOT / "splat" / "images" / "splat-trainer" / "pipeline_common.sh"
COLMAP_OUTPUT_HELPERS = (
    REPO_ROOT / "splat" / "images" / "colmap-runner" / "colmap_output_helpers.sh"
)
TRAINING_OUTPUT_HELPERS = (
    REPO_ROOT / "splat" / "images" / "splat-trainer" / "nerfstudio_output_helpers.sh"
)
COLMAP_RUNNER = REPO_ROOT / "splat" / "images" / "colmap-runner" / "run_colmap.sh"
TRAINING_RUNNER = REPO_ROOT / "splat" / "images" / "splat-trainer" / "run_train.sh"


def run_pipeline_shell(
    script: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run one isolated shell snippet after loading the shared pipeline helper."""

    command = f"set -euo pipefail\nsource '{PIPELINE_COMMON}'\n{script}"
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", command],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def test_checkpoint_scheduler_skips_zero_interval() -> None:
    """Keep a disabled checkpoint interval from starting an uploader process."""

    proc = run_pipeline_shell(
        "upload_checkpoint() { exit 99; }\n"
        "CHECKPOINT_INTERVAL=0\n"
        "start_checkpoint_loop CHECKPOINT_INTERVAL 1 test upload_checkpoint\n"
        "printf '%s\\n' \"${checkpoint_loop_pid}\"\n"
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "\n"


def test_checkpoint_scheduler_rejects_invalid_and_too_small_intervals() -> None:
    """Preserve clear validation failures for malformed and unsafe checkpoint periods."""

    invalid = run_pipeline_shell(
        "upload_checkpoint() { :; }\n"
        "CHECKPOINT_INTERVAL=never\n"
        "start_checkpoint_loop CHECKPOINT_INTERVAL 30 test upload_checkpoint\n"
    )
    too_small = run_pipeline_shell(
        "upload_checkpoint() { :; }\n"
        "CHECKPOINT_INTERVAL=29\n"
        "start_checkpoint_loop CHECKPOINT_INTERVAL 30 test upload_checkpoint\n"
    )

    assert invalid.returncode == 1
    assert "CHECKPOINT_INTERVAL must be an integer (got: never)" in invalid.stderr
    assert too_small.returncode == 1
    assert "CHECKPOINT_INTERVAL too small (29); expected >= 30" in too_small.stderr


def test_checkpoint_scheduler_dispatches_action_and_stops(tmp_path: Path) -> None:
    """Dispatch the stage action from the shared loop and clear its retained PID on stop."""

    action_log = tmp_path / "actions.log"
    env = os.environ.copy()
    env["ACTION_LOG"] = str(action_log)

    proc = run_pipeline_shell(
        "upload_checkpoint() { printf 'tick\\n' >>\"${ACTION_LOG}\"; }\n"
        "CHECKPOINT_INTERVAL=1\n"
        "start_checkpoint_loop CHECKPOINT_INTERVAL 1 test upload_checkpoint\n"
        "for _ in {1..50}; do\n"
        '  if [[ -s "${ACTION_LOG}" ]]; then break; fi\n'
        "  /bin/sleep 0.1\n"
        "done\n"
        '[[ -s "${ACTION_LOG}" ]]\n'
        "stop_checkpoint_loop\n"
        "printf '%s\\n' \"${checkpoint_loop_pid}\"\n",
        env,
    )

    assert proc.returncode == 0, proc.stderr
    assert action_log.read_text(encoding="utf-8")
    assert proc.stdout.splitlines()[-1] == ""


def test_stage_helpers_do_not_reintroduce_checkpoint_schedulers() -> None:
    """Keep scheduling centralized while each runtime retains its own upload action."""

    colmap_source = COLMAP_OUTPUT_HELPERS.read_text(encoding="utf-8")
    training_source = TRAINING_OUTPUT_HELPERS.read_text(encoding="utf-8")
    colmap_runner = COLMAP_RUNNER.read_text(encoding="utf-8")
    training_runner = TRAINING_RUNNER.read_text(encoding="utf-8")

    assert "start_checkpoint_loop()" in PIPELINE_COMMON.read_text(encoding="utf-8")
    assert "start_checkpoint_loop()" not in colmap_source
    assert "start_checkpoint_loop()" not in training_source
    assert "stop_checkpoint_loop()" not in colmap_source
    assert "stop_checkpoint_loop()" not in training_source
    assert "checkpoint_pid=" not in colmap_source
    assert "checkpoint_pid=" not in training_source
    assert "upload_training_checkpoint()" in training_source
    assert "COLMAP_S3_CHECKPOINT_EVERY_SECONDS 30 COLMAP maybe_upload_s3" in colmap_runner
    assert (
        "TRAIN_S3_CHECKPOINT_EVERY_SECONDS 60 training upload_training_checkpoint"
        in training_runner
    )


def test_colmap_local_scratch_initializes_the_image_destination() -> None:
    """Keep local-scratch image copies on an explicit run-scoped destination."""

    runner = COLMAP_RUNNER.read_text(encoding="utf-8")

    assert 'local scratch_images=""' in runner
    assert 'scratch_images="${scratch_root%/}/images"' in runner
    assert 'rsync -a --delete "${staging_images_dir%/}/" "${scratch_images%/}/"' in runner
