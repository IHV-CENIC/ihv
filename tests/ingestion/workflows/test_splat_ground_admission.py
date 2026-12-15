"""Admit a fixed-pose candidate through the registration screen and support pruning."""

import json

import numpy as np
import pytest

from ingestion.workflows import splat_ground_admission as admission
from tests.support.colmap_model_test_support import colmap_stand_in, write_camera, write_points

SOURCE = "bnorth-0713/clip-001"
EVAL = {2}
WEAK = 4
SCREEN = {"min_points": 20, "min_source_fraction": 0.75}
SUBSET = {"minimum_image_points": 10}


def name(capture):
    """Return the role name of one capture of the single face."""
    split = "eval" if capture in EVAL else "train"
    return f"view-00/{split}_capture_{capture:06d}.jpg"


def write_candidate(root, *, extra=None):
    """Write six captures along x that see a grid of 40 points; one capture sees only 3."""
    root.mkdir()
    write_camera(root, (100.0, 100.0, 120.0, 100.0), size=240)
    # write_camera makes a square camera; give it the 240 by 200 size of the views.
    data = bytearray((root / "cameras.bin").read_bytes())
    data[24:32] = (200).to_bytes(8, "little")
    (root / "cameras.bin").write_bytes(bytes(data))
    grid = [(x, y, 10.0) for x in range(-1, 7) for y in (-1.0, -0.5, 0.0, 0.5, 1.0)]
    captures = list(range(6))
    names = [name(c) for c in captures] + ([extra] if extra else [])
    observations = {c: [] for c in range(len(names))}
    tracks = []
    for point, (x, y, z) in enumerate(grid, 1):
        track = []
        for c in range(len(names)):
            if c == WEAK and point > 3:
                continue
            observations[c].append((120 + 100 * (x - c) / z, 100 + 100 * y / z, point))
            track.append((c + 1, len(observations[c]) - 1))
        tracks.append((point, (x, y, z), 0.5, track))
    write_points(root, tracks)
    records = b""
    for c, image in enumerate(names):
        rows = observations[c]
        records += (
            np.array([c + 1], "<u4").tobytes()
            + np.array([1, 0, 0, 0, -float(c), 0, 0], "<f8").tobytes()
            + np.array([1], "<u4").tobytes()
            + image.encode()
            + b"\0"
            + np.array([len(rows)], "<u8").tobytes()
            + b"".join(
                np.array([u, v], "<f8").tobytes() + np.array([p], "<u8").tobytes()
                for u, v, p in rows
            )
        )
    (root / "images.bin").write_bytes(np.array([len(names)], "<u8").tobytes() + records)
    return [
        {
            "name": name(c),
            "source_id": SOURCE,
            "physical_capture_id": f"frame-{c}",
            "split": "eval" if c in EVAL else "train",
        }
        for c in captures
    ]


@pytest.fixture(autouse=True)
def stand_in_colmap(monkeypatch):
    """Run the COLMAP converter and deleter on the small models without the binary."""
    monkeypatch.setattr(admission.subprocess, "run", colmap_stand_in)


def test_unsupported_view_is_pruned_and_the_patch_admitted(tmp_path):
    """Drop the weak view, keep every pose and camera, and write the split lists."""
    rows = write_candidate(tmp_path / "candidate")
    summary = admission.admit_ground_patch(
        tmp_path / "candidate",
        rows,
        tmp_path / "admitted",
        screen_policy=SCREEN,
        subset_policy=SUBSET,
    )
    assert summary["status"] == "ground_geometry_admitted"
    assert summary["retained_images"] == 5
    assert summary["retained_captures_by_split"] == {"train": 4, "eval": 1}
    assert [list(step["unsupported_views"]) for step in summary["support_pruning"]] == [
        [name(WEAK)]
    ]
    assert summary["pose_change"]["max_rotation_deg"] == 0.0
    scene = tmp_path / "admitted/pilot"
    admitted = json.loads((scene / "expected-images.json").read_text())
    assert [row["name"] for row in admitted] == [name(c) for c in (0, 1, 2, 3, 5)]
    assert (scene / "train_list.txt").read_text().split() == [name(c) for c in (0, 1, 3, 5)]
    assert (scene / "val_list.txt").read_text().split() == [name(2)]
    assert (scene / "test_list.txt").read_text() == (scene / "val_list.txt").read_text()
    status = json.loads((tmp_path / "admitted/status.json").read_text())
    assert status == summary


def test_pruning_below_the_capture_floor_holds_the_patch(tmp_path):
    """Hold when the pruned training captures fall below the screen's capture fraction."""
    rows = write_candidate(tmp_path / "candidate")
    with pytest.raises(admission.AdmissionHold, match="too few captures"):
        admission.admit_ground_patch(
            tmp_path / "candidate",
            rows,
            tmp_path / "admitted",
            screen_policy={**SCREEN, "min_source_fraction": 0.85},
            subset_policy=SUBSET,
        )


def test_candidate_views_must_come_from_the_expected_set(tmp_path):
    """Reject a candidate that registers a view outside the expected images."""
    rows = write_candidate(tmp_path / "candidate", extra="view-00/train_capture_000099.jpg")
    with pytest.raises(ValueError, match="outside the expected"):
        admission.admit_ground_patch(tmp_path / "candidate", rows, tmp_path / "admitted")


def test_cli_writes_the_hold_and_exits_one(tmp_path):
    """Write a held status file and exit 1, as the held-out audit does on a hold."""
    rows = write_candidate(tmp_path / "candidate")
    expected = tmp_path / "expected-images.json"
    expected.write_text(json.dumps(rows))
    policy = tmp_path / "policy.json"
    held = {"screen": {**SCREEN, "min_source_fraction": 0.85}, "subset": SUBSET}
    policy.write_text(json.dumps(held))
    destination = tmp_path / "admitted"
    arguments = [str(tmp_path / "candidate"), str(expected), str(destination)]
    assert admission.main([*arguments, "--policy", str(policy)]) == 1
    status = json.loads((destination / "status.json").read_text())
    assert status["status"] == "admission_held"
    assert "too few captures" in status["reason"]
