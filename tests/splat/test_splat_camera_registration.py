"""Keep incomplete or degenerate camera tracks out of Gaussian training."""

import math

import pytest

from ingestion.workflows.splat_camera_registration import assess_camera_registration


def write_model(root, names, *, stationary=False, error=0.5, stationary_sources=()):
    root.mkdir()
    (root / "cameras.txt").write_text("1 PINHOLE 1280 1280 448 448 640 640\n")
    rows = []
    for ordinal, name in enumerate(names, 1):
        fixed = stationary or name.split("/")[0] in stationary_sources
        angle = ordinal * math.pi / 2 if fixed else 0
        w, z = math.cos(angle / 2), math.sin(angle / 2)
        tx, ty = (-math.cos(angle), -math.sin(angle)) if fixed else (-ordinal, 0)
        rows += [f"{ordinal} {w} 0 0 {z} {tx} {ty} 0 1 {name}\n", "0 0 1\n"]
    (root / "images.txt").write_text("# image records\n" + "".join(rows))
    (root / "points3D.txt").write_text(
        "".join(f"{i} {i} 1 2 128 128 128 {error} 1 0 2 0\n" for i in range(1, 5))
    )


def expected_images():
    return [
        {
            "name": f"{source}/frame_{i:04d}_{'eval' if i % 5 == 0 else 'train'}.jpg",
            "source_id": source,
            "physical_capture_id": str(i),
            "split": "eval" if i % 5 == 0 else "train",
        }
        for source, count in [("flight-0006", 100), ("flight-0007", 10)]
        for i in range(count)
    ]


def test_high_total_coverage_cannot_hide_one_poorly_registered_recording(tmp_path):
    expected = expected_images()
    names = [r["name"] for r in expected if r["source_id"] != "flight-0007"]
    names += [r["name"] for r in expected if r["source_id"] == "flight-0007"][:7]
    write_model(tmp_path / "model", names)
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert result["registered_image_fraction"] > 0.95
    assert "source_registration_incomplete:flight-0007" in result["holds"]
    assert result["status"] == "blocked"


def test_evaluation_coverage_is_required_even_with_enough_training_cameras(tmp_path):
    expected = expected_images()[:100]
    names = [r["name"] for r in expected if r["split"] == "train"]
    write_model(tmp_path / "model", names)
    result = assess_camera_registration(
        expected, tmp_path / "model", min_source_fraction=0.7, min_points=3
    )
    assert "evaluation_captures_missing:flight-0006" in result["holds"]


def test_panorama_rotations_at_one_center_do_not_establish_translation(tmp_path):
    expected = expected_images()[:10]
    write_model(tmp_path / "model", [r["name"] for r in expected], stationary=True)
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert "camera_centers_have_no_extent" in result["holds"]


def test_registered_sources_pass_the_screen_without_claiming_geometry_or_splat_quality(
    tmp_path,
):
    expected = expected_images()
    write_model(tmp_path / "model", [r["name"] for r in expected])
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert result["status"] == "registration_screen_passed"
    assert result["holds"] == []
    assert result["geometry_quality"] == "unverified"
    assert result["splat_quality"] == "not_evaluated"


def test_one_registered_panorama_view_cannot_hide_other_missing_view_directions(tmp_path):
    expected = [
        {
            "name": f"view-{view}/frame-{i}.jpg",
            "source_id": "ground",
            "physical_capture_id": str(i),
            "split": "eval" if i % 5 == 0 else "train",
        }
        for i in range(10)
        for view in range(4)
    ]
    write_model(
        tmp_path / "model", [r["name"] for r in expected if r["name"].startswith("view-0/")]
    )
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert result["by_source"]["ground"]["registered_fraction"] == 1
    assert "source_view_registration_incomplete:ground" in result["holds"]


def test_virtual_views_cannot_cross_the_train_eval_boundary(tmp_path):
    expected = [
        {
            "name": f"view-{i}/frame.jpg",
            "source_id": "ground",
            "physical_capture_id": "one-position",
            "split": split,
        }
        for i, split in enumerate(["train", "eval"])
    ]
    with pytest.raises(ValueError, match="one physical capture"):
        assess_camera_registration(expected, tmp_path / "unused")


def test_large_reprojection_error_holds_training_even_with_full_camera_coverage(tmp_path):
    expected = expected_images()
    write_model(tmp_path / "model", [r["name"] for r in expected], error=4)
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert "high_median_reprojection_error" in result["holds"]


def test_a_few_eval_poses_cannot_hide_a_mostly_missing_evaluation_split(tmp_path):
    expected = expected_images()[:100]
    names = [r["name"] for r in expected if r["split"] == "train"]
    names += [r["name"] for r in expected if r["split"] == "eval"][:1]
    write_model(tmp_path / "model", names)
    result = assess_camera_registration(
        expected, tmp_path / "model", min_source_fraction=0.8, min_points=3
    )
    assert result["registered_image_fraction"] > 0.8
    assert "evaluation_captures_missing:flight-0006" not in result["holds"]
    assert "evaluation_capture_coverage_incomplete:flight-0006" in result["holds"]


@pytest.mark.parametrize("error,exit_code", [(0.5, 0), (4, 2)])
def test_camera_screen_cli_writes_evidence_and_blocks_failed_training_gate(
    tmp_path, error, exit_code
):
    import json
    import subprocess
    import sys

    expected = expected_images()
    expected_path = tmp_path / "expected.json"
    expected_path.write_text(json.dumps(expected))
    write_model(tmp_path / "model", [r["name"] for r in expected], error=error)
    output = tmp_path / "screen.json"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ingestion.workflows.splat_camera_registration",
            "--expected",
            str(expected_path),
            "--model",
            str(tmp_path / "model"),
            "--output",
            str(output),
            "--min-points",
            "3",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == exit_code, result.stderr
    report = json.loads(output.read_text())
    assert report["status"] == ("blocked" if exit_code else "registration_screen_passed")
    assert report["geometry_quality"] == "unverified"


def test_moving_drone_cannot_hide_a_frozen_ground_recording(tmp_path):
    expected = expected_images()
    write_model(
        tmp_path / "model",
        [r["name"] for r in expected],
        stationary_sources={"flight-0007"},
    )
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert result["registered_image_fraction"] == 1
    assert result["camera_center_extent_model_units"] > 1
    assert "source_camera_centers_have_no_extent:flight-0007" in result["holds"]
