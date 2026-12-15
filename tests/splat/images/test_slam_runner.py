"""Behavior of the equirectangular SLAM runner with stand-ins for ffmpeg and stella_vslam."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]
RUNNER_DIR = ROOT / "splat/images/slam-runner"
RUNNER = RUNNER_DIR / "run_equirect_slam.sh"
CONFIG_TEMPLATE = RUNNER_DIR / "equirectangular.yaml"

# The ffmpeg stand-in copies the input and records the scale filter. The SLAM stand-in records
# its arguments and image names, then writes one TUM pose for each image, like the example.
FAKE_FFMPEG = """#!/usr/bin/env bash
set -eu
while (($#)); do
	case "$1" in
	-i) src="$2"; shift 2 ;;
	-vf) printf '%s\\n' "$2" >>"$FAKE_LOG/ffmpeg-filters"; shift 2 ;;
	*) dest="$1"; shift ;;
	esac
done
cp "$src" "$dest"
"""
FAKE_SLAM = """#!/usr/bin/env bash
set -eu
printf '%s\\n' "$@" >"$FAKE_LOG/slam-args"
while (($#)); do
	case "$1" in
	-d) images="$2"; shift 2 ;;
	--eval-log-dir) logs="$2"; shift 2 ;;
	-o) map="$2"; shift 2 ;;
	*) shift ;;
	esac
done
ls "$images" >"$FAKE_LOG/slam-images"
i=0
for name in $(ls "$images"); do
	printf '%s 0 0 0 0 0 0 1\\n' "$i" >>"$logs/frame_trajectory.txt"
	i=$((i + 1))
done
head -n 1 "$logs/frame_trajectory.txt" >"$logs/keyframe_trajectory.txt"
: >"$logs/track_times.txt"
: >"$map"
"""


def _panorama(root: Path, batch: str, frame: int) -> None:
    folder = root / batch / "panoramas"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{frame}.jpg").write_text(f"frame {frame}", encoding="utf-8")


def _run(tmp_path: Path, **overrides: str) -> subprocess.CompletedProcess[str]:
    bin_dir = tmp_path / "bin"
    log_dir = tmp_path / "log"
    log_dir.mkdir(exist_ok=True)
    bin_dir.mkdir(exist_ok=True)
    write_executable(bin_dir / "ffmpeg", FAKE_FFMPEG)
    write_executable(bin_dir / "run_image_slam", FAKE_SLAM)
    vocab = tmp_path / "orb_vocab.fbow"
    vocab.write_text("vocab", encoding="utf-8")
    env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_LOG": str(log_dir),
        "PANORAMA_ROOT": str(tmp_path / "panoramas"),
        "OUTPUT_DIR": str(tmp_path / "out"),
        "SCRATCH_DIR": str(tmp_path / "scratch"),
        "SLAM_VOCAB": str(vocab),
        "SLAM_CONFIG_TEMPLATE": str(CONFIG_TEMPLATE),
        "RESIZE_JOBS": "2",
        **overrides,
    }
    return subprocess.run(
        ["bash", str(RUNNER)], env=env, capture_output=True, text=True, check=False
    )


@pytest.fixture
def panoramas(tmp_path: Path) -> Path:
    root = tmp_path / "panoramas"
    for frame in (0, 15, 30):
        _panorama(root, "batch-0000", frame)
    for frame in (45, 1005):
        _panorama(root, "batch-0001", frame)
    return root


def test_stages_the_frame_range_in_numeric_order(tmp_path: Path, panoramas: Path) -> None:
    """Bare frame names sort as numbers, and the staged names keep that order for the example."""
    result = _run(tmp_path, FRAME_FIRST="15", FRAME_LAST="1005")
    assert result.returncode == 0, result.stderr
    out = tmp_path / "out"
    rows = [line.split("\t") for line in (out / "frames.tsv").read_text().splitlines()]
    assert rows[0] == ["sequence", "frame", "timestamp", "source"]
    assert [(row[0], row[1]) for row in rows[1:]] == [
        ("0", "15"),
        ("1", "30"),
        ("2", "45"),
        ("3", "1005"),
    ]
    assert rows[1][3].endswith("batch-0000/panoramas/15.jpg")
    assert (tmp_path / "log/slam-images").read_text().split() == [
        "000000.jpg",
        "000001.jpg",
        "000002.jpg",
        "000003.jpg",
    ]
    staged = tmp_path / "scratch/images/000003.jpg"
    assert staged.read_text() == "frame 1005"


def test_renders_the_config_and_reports_tracked_frames(tmp_path: Path, panoramas: Path) -> None:
    """The rendered settings carry the size, rate and masks, and the receipt counts poses."""
    result = _run(tmp_path, SLAM_FPS="4", SLAM_COLS="2048", SLAM_ROWS="1024")
    assert result.returncode == 0, result.stderr
    out = tmp_path / "out"
    config = yaml.safe_load((out / "config.yaml").read_text())
    assert config["Camera"]["model"] == "equirectangular"
    assert (config["Camera"]["fps"], config["Camera"]["cols"], config["Camera"]["rows"]) == (
        4.0,
        2048,
        1024,
    )
    assert config["Preprocessing"]["mask_rectangles"] == [
        [0.0, 1.0, 0.0, 0.05],
        [0.0, 1.0, 0.85, 1.0],
    ]
    filters = set((tmp_path / "log/ffmpeg-filters").read_text().split())
    assert filters == {"scale=2048:1024"}
    args = (tmp_path / "log/slam-args").read_text().split()
    for flag in ("--no-sleep", "--auto-term", "--wait-loop-ba"):
        assert flag in args
    assert args[args.index("--viewer") + 1] == "none"
    receipt = json.loads((out / "receipt.json").read_text())
    assert receipt["status"] == "finished"
    assert receipt["frames"] == 5
    assert receipt["tracked_frames"] == 5
    assert receipt["keyframes"] == 1
    assert (receipt["first_frame"], receipt["last_frame"]) == (0, 1005)
    rows = (out / "frames.tsv").read_text().splitlines()
    assert rows[2].split("\t")[2] == "0.250000"


def test_refuses_an_existing_output_folder(tmp_path: Path, panoramas: Path) -> None:
    """A rerun never writes into the folder of an earlier run."""
    (tmp_path / "out").mkdir()
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert not (tmp_path / "log/slam-args").exists()


def test_refuses_a_frame_held_by_two_batches(tmp_path: Path, panoramas: Path) -> None:
    """Two copies of one source frame stop the run before tracking."""
    _panorama(panoramas, "batch-0001", 30)
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "frame 30" in result.stderr
    assert not (tmp_path / "log/slam-args").exists()


def test_refuses_an_empty_selection(tmp_path: Path, panoramas: Path) -> None:
    """A frame range with no panoramas fails with its range in the message."""
    result = _run(tmp_path, FRAME_FIRST="2000")
    assert result.returncode != 0
    assert "no panoramas" in result.stderr
