"""Keep incomplete or degenerate camera tracks out of Gaussian training."""

import math

import pytest

from ingestion.workflows.splat_camera_registration import (
    assess_camera_registration,
    assess_directional_coverage,
)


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
    """Hold training when one recording registers too few captures, whatever the total."""
    expected = expected_images()
    names = [r["name"] for r in expected if r["source_id"] != "flight-0007"]
    names += [r["name"] for r in expected if r["source_id"] == "flight-0007"][:7]
    write_model(tmp_path / "model", names)
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert result["registered_image_fraction"] > 0.95
    assert "source_registration_incomplete:flight-0007" in result["holds"]
    assert result["status"] == "blocked"


def test_evaluation_coverage_is_required_even_with_enough_training_cameras(tmp_path):
    """Hold a source that registers no evaluation captures, even with full training."""
    expected = expected_images()[:100]
    names = [r["name"] for r in expected if r["split"] == "train"]
    write_model(tmp_path / "model", names)
    result = assess_camera_registration(
        expected, tmp_path / "model", min_source_fraction=0.7, min_points=3
    )
    assert "evaluation_captures_missing:flight-0006" in result["holds"]


def test_panorama_rotations_at_one_center_do_not_establish_translation(tmp_path):
    """Hold a model whose cameras only rotate about one center with no translation."""
    expected = expected_images()[:10]
    write_model(tmp_path / "model", [r["name"] for r in expected], stationary=True)
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert "camera_centers_have_no_extent" in result["holds"]


def test_registered_sources_pass_the_screen_without_claiming_geometry_or_splat_quality(
    tmp_path,
):
    """Pass full registration but leave geometry unverified and splat quality unevaluated."""
    expected = expected_images()
    write_model(tmp_path / "model", [r["name"] for r in expected])
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert result["status"] == "registration_screen_passed"
    assert result["holds"] == []
    assert result["geometry_quality"] == "unverified"
    assert result["splat_quality"] == "not_evaluated"


def test_one_registered_panorama_view_cannot_hide_other_missing_view_directions(tmp_path):
    """Hold a source when one view direction registers but the other directions do not."""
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
    """Reject views of one physical capture that are split across train and evaluation."""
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


@pytest.mark.parametrize("missing", [range(3), range(12, 15), range(27, 30)])
def test_directional_coverage_rejects_consecutive_gaps_at_any_part_of_walk(missing):
    """Report leading, interior, and trailing gaps even at 90 percent coverage."""
    expected = {
        direction: [f"{direction}/{capture:03}.jpg" for capture in range(30)]
        for direction in ("forward", "right", "back", "left")
    }
    dropped = {expected["right"][capture] for capture in missing}
    supported = {name for names in expected.values() for name in names} - dropped

    report = assess_directional_coverage(
        expected, supported, min_direction_fraction=0.85, max_consecutive_missing=2
    )

    assert report["by_direction"]["right"]["supported_fraction"] == pytest.approx(0.9)
    assert report["by_direction"]["right"]["longest_missing_run"] == 3
    assert report["holds"] == ["directional_coverage_gap:right"]


def test_directional_coverage_accepts_supported_views_with_a_short_gap():
    """Keep a direction when its fraction and consecutive gap meet the policy."""
    expected = {"right": [f"right/{capture}.jpg" for capture in range(20)]}

    report = assess_directional_coverage(
        expected,
        set(expected["right"]) - {"right/9.jpg", "right/10.jpg"},
        min_direction_fraction=0.85,
        max_consecutive_missing=2,
    )

    assert report["status"] == "directional_coverage_passed"
    assert report["by_direction"]["right"]["longest_missing_run"] == 2


@pytest.mark.parametrize("cli_policy", ["valid", "null"])
def test_registration_policy_uses_selected_geometry_against_full_direction_plan(
    tmp_path, cli_policy
):
    """Make the CLI hold the gapped model and reject an explicitly null policy."""
    import json
    import subprocess
    import sys

    directions = {
        direction: [f"{direction}/{capture:03}.jpg" for capture in range(30)]
        for direction in ("forward", "right", "back", "left")
    }
    expected = [
        {
            "name": name,
            "source_id": "walk",
            "physical_capture_id": str(capture),
            "split": "eval" if capture % 5 == 0 else "train",
        }
        for names in directions.values()
        for capture, name in enumerate(names)
    ]
    removed = set(directions["right"][12:15])
    model = tmp_path / "model"
    write_model(model, [row["name"] for row in expected if row["name"] not in removed])
    assert assess_camera_registration(expected, model, min_points=3)["holds"] == []

    expected_path = tmp_path / "expected.json"
    policy_path = tmp_path / "policy.json"
    output = tmp_path / "screen.json"
    expected_path.write_text(json.dumps(expected))
    policy = {
        "expected_directions": directions,
        "min_direction_fraction": 0.85,
        "max_consecutive_missing": 2,
    }
    policy_path.write_text(json.dumps(policy if cli_policy == "valid" else None))
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ingestion.workflows.splat_camera_registration",
            "--expected",
            str(expected_path),
            "--model",
            str(model),
            "--output",
            str(output),
            "--min-points",
            "3",
            "--directional-policy",
            str(policy_path),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    if cli_policy == "null":
        assert "must contain a JSON object" in result.stderr
        assert not output.exists()
        return
    report = json.loads(output.read_text())
    assert report["status"] == "blocked"
    assert (
        report["holds"]
        == report["directional_coverage"]["holds"]
        == ["directional_coverage_gap:right"]
    )


def test_large_reprojection_error_holds_training_even_with_full_camera_coverage(tmp_path):
    """Hold training on a high median reprojection error, even with full coverage."""
    expected = expected_images()
    write_model(tmp_path / "model", [r["name"] for r in expected], error=4)
    result = assess_camera_registration(expected, tmp_path / "model", min_points=3)
    assert "high_median_reprojection_error" in result["holds"]


def test_a_few_eval_poses_cannot_hide_a_mostly_missing_evaluation_split(tmp_path):
    """Hold a source whose evaluation split is mostly unregistered, even with some poses."""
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
    """Make the CLI write its report each time and exit 2 when the screen holds."""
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
    """Hold a recording whose camera centers do not move, even when other sources move."""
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
