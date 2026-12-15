"""Confirm that fixed-pose triangulation leaves every image pose unchanged."""

import json
import math

import numpy as np
import pytest

from ingestion.workflows.splat_fixed_pose import main, pose_change
from tests.support.colmap_model_test_support import write_camera, write_images

NAMES = [f"view-0{face}/train_capture_{c:06d}.jpg" for c in range(5) for face in (0, 1)]


def turn(degrees, axis=(0.0, 0.0, 1.0)):
    """Return the rotation matrix of a turn about a unit axis."""
    x, y, z = axis
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array(
        [
            [c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
            [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
            [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)],
        ]
    )


def write_model(root, *, nudge=None, names=NAMES, focal=400.0, observations=3):
    """Write a model; ``nudge`` maps a name to an extra turn in degrees about the x axis."""
    root.mkdir()
    rows = []
    for index, image in enumerate(names):
        r = turn(17 * index + 5, (0.6, 0.0, 0.8)) @ turn(
            (nudge or {}).get(image, 0), (1, 0, 0)
        )
        pixels = np.full((observations, 2), 10.0)
        rows.append((image, r, np.array([0.3 * index, -1.0, 2.0]), pixels, np.arange(1, 4)))
    write_images(root, rows)
    write_camera(root, (focal, focal, 320.0, 320.0), size=640)
    return root


def test_identical_models_show_no_change(tmp_path):
    """Report exact zeros for two models with the same poses and different observations."""
    a = write_model(tmp_path / "a")
    b = write_model(tmp_path / "b", observations=1)
    assert pose_change(a, b) == {
        "images": 10,
        "max_rotation_deg": 0.0,
        "max_center_shift": 0.0,
    }


def test_small_turns_are_measured_exactly(tmp_path):
    """Measure a 1e-7 degree turn, below the 1e-6 limit, to within one percent."""
    a = write_model(tmp_path / "a")
    b = write_model(tmp_path / "b", nudge={NAMES[3]: 1e-7})
    change = pose_change(a, b)
    assert change["max_rotation_deg"] == pytest.approx(1e-7, rel=0.01)
    assert change["max_center_shift"] > 0


def test_models_must_register_the_same_images(tmp_path):
    """Reject a rebuild that drops an image."""
    a = write_model(tmp_path / "a")
    b = write_model(tmp_path / "b", names=NAMES[:-1])
    with pytest.raises(ValueError, match="different images"):
        pose_change(a, b)


def test_a_pruned_model_compares_only_the_images_it_keeps(tmp_path):
    """Accept a model that drops views of its source, but not one that adds a view."""
    full = write_model(tmp_path / "full")
    pruned = write_model(tmp_path / "pruned", names=NAMES[:-2])
    assert pose_change(full, pruned, subset=True) == {
        "images": 8,
        "max_rotation_deg": 0.0,
        "max_center_shift": 0.0,
    }
    with pytest.raises(ValueError, match="different images"):
        pose_change(pruned, full, subset=True)


def test_cli_holds_on_drift_or_changed_cameras(tmp_path, capsys):
    """Return 0 when poses and cameras hold, and 1 with the reason otherwise."""
    a = write_model(tmp_path / "a")
    assert main([str(a), str(write_model(tmp_path / "same"))]) == 0
    assert main([str(a), str(write_model(tmp_path / "turned", nudge={NAMES[0]: 0.01}))]) == 1
    loose = ["--max-rotation-deg", "0.1", "--max-center-shift", "1"]
    assert main([str(a), str(tmp_path / "turned"), *loose]) == 0
    assert main([str(a), str(write_model(tmp_path / "focal", focal=401.0))]) == 1
    lines = [
        json.loads(line.split(" ", 1)[1])
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("FIXED_POSE_CHECK ")
    ]
    assert [line["status"] for line in lines] == ["passed", "blocked", "passed", "blocked"]
    assert lines[1]["holds"] == ["rotation", "center"]
    assert lines[3]["holds"] == ["changed:cameras.bin"]
