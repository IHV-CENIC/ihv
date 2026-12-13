"""Stage COLMAP images on node scratch only after the S3 download fills the input folder."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).parents[3]
RUNNER_ROOT = ROOT / "splat/images/colmap-runner"

HARNESS = """
set -euo pipefail
source "$RUNTIME/run_colmap.sh"
aws_retry() { mkdir -p "$4"; printf jpg > "$4/downloaded.jpg"; }
validate_images() { :; }
start_checkpoint_loop() { :; }
stop_checkpoint_loop() { :; }
write_versions_json() { :; }
run_colmap_reconstruction() {
    printf '%s\\n' "$2" > "$OUT/images_dir"
    ls "$2" > "$OUT/images"
}
copy_colmap_outputs() { :; }
maybe_upload_s3() { :; }
main
"""


def _run(tmp_path: Path, *, local_scratch: str) -> subprocess.CompletedProcess[str]:
    """Run the runner's main flow with the S3 transfer and COLMAP itself stubbed."""
    runtime = tmp_path / "bin"
    runtime.mkdir()
    for script in RUNNER_ROOT.glob("*.sh"):
        shutil.copy(script, runtime / script.name)
    shutil.copy(ROOT / "splat/images/splat-trainer/pipeline_common.sh", runtime)
    (tmp_path / "scratch").mkdir()
    env = {
        "PATH": os.environ["PATH"],
        "RUNTIME": str(runtime),
        "OUT": str(tmp_path),
        "WORK_DIR": str(tmp_path / "work"),
        "IMAGES_DIR": str(tmp_path / "work/input/images"),
        "SCRATCH_DIR": str(tmp_path / "scratch"),
        "LOCAL_SCRATCH": local_scratch,
        "RUN_ID": "run",
        "S3_BUCKET": "bucket",
        "S3_PREFIX_IN": "prefix/",
    }
    return subprocess.run(
        ["bash", "-c", HARNESS], env=env, capture_output=True, text=True, timeout=30
    )


@pytest.mark.parametrize(
    ("local_scratch", "expected"), [("1", "scratch/run/images"), ("0", "work/input/images")]
)
def test_a_fresh_claim_folder_downloads_before_the_scratch_copy(
    tmp_path: Path, local_scratch: str, expected: str
) -> None:
    """Start in an empty claim folder, as an isolated run does, and use the download."""
    result = _run(tmp_path, local_scratch=local_scratch)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "images_dir").read_text().strip() == str(tmp_path / expected)
    assert (tmp_path / "images").read_text().split() == ["downloaded.jpg"]


def test_a_reused_claim_folder_reconstructs_only_the_new_download(tmp_path: Path) -> None:
    """Keep an image of an earlier run out of the scratch copy that COLMAP reads."""
    earlier = tmp_path / "work/input/images"
    earlier.mkdir(parents=True)
    (earlier / "earlier.jpg").write_text("jpg")

    result = _run(tmp_path, local_scratch="1")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "images").read_text().split() == ["downloaded.jpg"]
