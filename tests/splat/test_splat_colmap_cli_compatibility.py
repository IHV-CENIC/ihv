"""Exercise reconstruction options against the COLMAP 3 and 4 CLI contracts."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).parents[2]


@pytest.mark.parametrize("modern", [False, True])
@pytest.mark.parametrize("calibrated", [False, True])
@pytest.mark.parametrize("fix_intrinsics", [None, "0", "1", "invalid"])
def test_colmap_runner_uses_native_option_family_and_balanced_video_preset(
    tmp_path, modern, calibrated, fix_intrinsics
):
    """Use the installed COLMAP flag names and preset values, and fix intrinsics by policy."""
    python = tmp_path / "python3"
    write_executable(python, f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    executable = tmp_path / "colmap"
    capture = tmp_path / "commands.jsonl"
    write_executable(
        executable,
        f"""#!{sys.executable}
import json,os,sys
if '-h' in sys.argv:
    prefix = 'Feature' if {modern!r} else 'Sift'
    print(f'--{{prefix}}Extraction.use_gpu --{{prefix}}Matching.use_gpu')
    if sys.argv[1] == 'mapper' and {modern!r}: print('--Mapper.ba_use_gpu')
else:
    with open(os.environ['COLMAP_CAPTURE'], 'a') as f: f.write(json.dumps(sys.argv[1:])+'\\n')
""",
    )
    work = tmp_path / "work"
    (work / "logs").mkdir(parents=True)
    (work / "masks").mkdir()
    (work / "rig.json").write_text("[]")
    (work / "pairs.txt").write_text("a.jpg b.jpg\n")
    script = """set -euo pipefail
require() { :; }; log() { :; }; die() { echo "$*" >&2; exit 2; }
timing_log() { :; }; maybe_checkpoint_after_phase() { :; }
source "$HELPER"
run_colmap_reconstruction "$WORK_DIR/database.db" "$WORK_DIR/images" "$WORK_DIR/colmap"
"""
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "COLMAP_CAPTURE": str(capture),
        "COLMAP_GPU_COUNT": "0",
        "COLMAP_CAMERA_PARAMS": "1280,1280,960,540,0,0,0,0",
        "HELPER": str(ROOT / "splat/images/colmap-runner/colmap_reconstruction_helpers.sh"),
        "COLMAP_PRESET": "balanced_video",
        "COLMAP_CONFIG_PATH": str(ROOT / "splat/configs/colmap.yaml"),
        "WORK_DIR": str(work),
    }
    env.pop("COLMAP_MAPPER_FIX_INTRINSICS", None)
    if fix_intrinsics is not None:
        env["COLMAP_MAPPER_FIX_INTRINSICS"] = fix_intrinsics
    if calibrated:
        env.update(
            COLMAP_MASK_PATH=str(work / "masks"),
            COLMAP_RIG_CONFIG=str(work / "rig.json"),
            COLMAP_EXTRA_PAIRS=str(work / "pairs.txt"),
        )
    result = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)
    if fix_intrinsics == "invalid":
        assert result.returncode != 0
        assert "COLMAP_MAPPER_FIX_INTRINSICS must be 0 or 1" in result.stderr
        assert not capture.exists(), "Invalid calibration policy started native processing"
        return
    assert result.returncode == 0, result.stderr
    commands = [json.loads(line) for line in capture.read_text().splitlines()]
    features = next(c for c in commands if c[0] == "feature_extractor")
    matching = next(c for c in commands if c[0] == "sequential_matcher")
    extraction_prefix = "FeatureExtraction" if modern else "SiftExtraction"
    matching_prefix = "FeatureMatching" if modern else "SiftMatching"
    assert f"--{extraction_prefix}.max_image_size" in features
    assert matching[matching.index(f"--{matching_prefix}.max_num_matches") + 1] == "16384"
    assert matching[matching.index(f"--{matching_prefix}.num_threads") + 1] == "1"
    assert features[features.index("--SiftExtraction.max_num_features") + 1] == "16384"
    assert features[features.index("--ImageReader.single_camera") + 1] == "false"
    assert features[features.index(f"--{extraction_prefix}.use_gpu") + 1] == "0"
    assert matching[matching.index(f"--{matching_prefix}.use_gpu") + 1] == "0"
    assert features[features.index("--ImageReader.single_camera_per_folder") + 1] == "true"
    assert matching[matching.index(f"--{matching_prefix}.guided_matching") + 1] == "true"
    assert matching[matching.index("--SequentialMatching.overlap") + 1] == "20"
    assert (
        features[features.index("--ImageReader.camera_params") + 1]
        == "1280,1280,960,540,0,0,0,0"
    )
    mapper = next(c for c in commands if c[0] == "mapper")
    fixed = calibrated if fix_intrinsics is None else fix_intrinsics == "1"
    for setting in ["focal_length", "principal_point", "extra_params"]:
        flag = "--Mapper.ba_refine_" + setting
        assert (flag in mapper) == fixed
        if fixed:
            assert mapper[mapper.index(flag) + 1] == "0"
    assert ("--Mapper.ba_use_gpu" in mapper) == modern
    if modern:
        assert mapper[mapper.index("--Mapper.ba_use_gpu") + 1] == "0"
    if calibrated:
        assert features[features.index("--ImageReader.mask_path") + 1] == str(work / "masks")
        steps = [c[0] for c in commands]
        assert steps.index("rig_configurator") < steps.index("sequential_matcher")
        assert (
            steps.index("sequential_matcher")
            < steps.index("matches_importer")
            < steps.index("mapper")
        )
        assert mapper[mapper.index("--Mapper.ba_refine_sensor_from_rig") + 1] == "0"
    else:
        assert "--ImageReader.mask_path" not in features
        assert "--Mapper.ba_refine_sensor_from_rig" not in mapper
