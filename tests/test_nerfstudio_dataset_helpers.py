"""Regression tests for direct Nerfstudio training-input and dataset ownership."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
TRAINER_ROOT = REPO_ROOT / "splat" / "images" / "splat-trainer"
PIPELINE_COMMON = TRAINER_ROOT / "pipeline_common.sh"
DATASET_HELPERS = TRAINER_ROOT / "nerfstudio_dataset_helpers.sh"


def run_dataset_shell(
    script: str,
    *,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a shell snippet with the shared runtime and dataset owner loaded."""

    command = (
        f"set -euo pipefail\nsource '{PIPELINE_COMMON}'\nsource '{DATASET_HELPERS}'\n{script}"
    )
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", command],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def test_training_input_owner_resolves_shared_colmap_paths(tmp_path: Path) -> None:
    """Resolve one canonical image, database, sparse-root, and selected-model contract."""

    images_dir = tmp_path / "input" / "images"
    colmap_root = tmp_path / "input" / "colmap"
    model_dir = colmap_root / "sparse" / "9"
    images_dir.mkdir(parents=True)
    model_dir.mkdir(parents=True)
    (colmap_root / "database.db").write_bytes(b"db")
    env = os.environ.copy()
    env.update(
        {
            "IMAGES_DIR": str(images_dir),
            "COLMAP_OUTPUT_DIR": str(colmap_root),
            "LOCAL_SCRATCH": "0",
        }
    )

    proc = run_dataset_shell(
        "find_first_colmap_model_dir() { printf '%s/9\\n' \"$1\"; }\n"
        "prepare_nerfstudio_training_inputs\n"
        'printf \'%s\\n\' "$TRAINING_IMAGES_DIR" "$TRAINING_INPUT_IMAGES_DIR" '
        '"$TRAINING_COLMAP_ROOT" "$TRAINING_COLMAP_DB_PATH" '
        '"$TRAINING_COLMAP_SPARSE_ROOT" "$TRAINING_COLMAP_MODEL_DIR"\n',
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        str(images_dir),
        str(images_dir),
        str(colmap_root),
        str(colmap_root / "database.db"),
        str(colmap_root / "sparse"),
        str(model_dir),
    ]


def test_dataset_owner_validates_required_frame_caches(tmp_path: Path) -> None:
    """Require every declared frame in the primary and quarter-resolution caches."""

    dataset_dir = tmp_path / "dataset"
    for cache_name in ("images", "images_4"):
        cache_dir = dataset_dir / cache_name
        cache_dir.mkdir(parents=True)
        (cache_dir / "frame-1.jpg").write_bytes(b"frame")
    (dataset_dir / "transforms.json").write_text(
        json.dumps({"frames": [{"file_path": "images/frame-1.jpg"}]}),
        encoding="utf-8",
    )

    valid = run_dataset_shell(f"validate_nerfstudio_dataset '{dataset_dir}'\n")
    (dataset_dir / "images_4" / "frame-1.jpg").unlink()
    missing = run_dataset_shell(f"validate_nerfstudio_dataset '{dataset_dir}'\n")

    assert valid.returncode == 0, valid.stderr
    assert missing.returncode != 0
    assert "images_4 is missing 1 frame(s): frame-1.jpg" in missing.stderr


def test_dataset_owner_repairs_numbered_caches_with_hard_links(tmp_path: Path) -> None:
    """Rebuild every numbered cache from the processed primary image set."""

    dataset_dir = tmp_path / "dataset"
    source_dir = dataset_dir / "images"
    source_dir.mkdir(parents=True)
    source_path = source_dir / "frame-1.jpg"
    source_path.write_bytes(b"frame")
    (dataset_dir / "images_4").mkdir()
    (dataset_dir / "images_4" / "stale.jpg").write_bytes(b"stale")
    (dataset_dir / "transforms.json").write_text(
        json.dumps({"frames": [{"file_path": "images/frame-1.jpg"}]}),
        encoding="utf-8",
    )

    proc = run_dataset_shell(f"repair_nerfstudio_cache '{dataset_dir}'\n")

    assert proc.returncode == 0, proc.stderr
    for cache_name in ("images_2", "images_4", "images_8"):
        repaired_path = dataset_dir / cache_name / "frame-1.jpg"
        assert repaired_path.is_file()
        assert repaired_path.stat().st_ino == source_path.stat().st_ino
    assert not (dataset_dir / "images_4" / "stale.jpg").exists()
