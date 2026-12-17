"""Check the seed fill on a small synthetic model with one interior hole and open edges."""

import json
from pathlib import Path
import struct

import pytest

from ingestion.workflows.splat_geometry import audit
from ingestion.workflows.splat_seed_fill import (
    DEFAULT_SEED_FILL_POLICY,
    fill_seed_holes,
    splits_from_names,
    main,
)

IDENTITY = [
    [1.0, 0.0, 0.0, 0.0],
    [0.0, 1.0, 0.0, 0.0],
    [0.0, 0.0, 1.0, 0.0],
    [0.0, 0.0, 0.0, 1.0],
]
NAMES = [f"img_{ident}.jpg" for ident in range(1, 7)]
SPLITS = {name: "train" for name in NAMES}


def write_model(root: Path, names: list[str] = NAMES) -> int:
    """Write a 10 m by 10 m ground grid of seeds at z 0 with canopy rows at z 2.

    A 1 m square at x 4..5, y 4..5 has no seed. Six pinhole cameras look straight down from
    30 m, and each sees point 1, so the native audit has observations to score. It returns
    the seed count.
    """
    root.mkdir(parents=True)
    # Camera 1: PINHOLE, 1000 x 1000, f 500.
    (root / "cameras.bin").write_bytes(
        struct.pack("<Q", 1)
        + struct.pack("<iiQQ", 1, 1, 1000, 1000)
        + struct.pack("<4d", 500, 500, 500, 500)
    )
    images = struct.pack("<Q", len(names))
    for ident, name in enumerate(names, 1):
        # A camera at (cx, 5, 30) that looks down: R = diag(1, -1, -1), t = -R c.
        cx, cy, cz = 5.0 + 0.1 * ident, 5.0, 30.0
        images += struct.pack("<IdddddddI", ident, 0.0, 1.0, 0.0, 0.0, -cx, cy, cz, 1)
        u, v = 500 * (0.125 - cx) / cz + 500, 500 * (cy - 0.125) / cz + 500
        images += name.encode() + b"\0" + struct.pack("<Q", 1)
        images += struct.pack("<ddQ", u, v, 1)
    (root / "images.bin").write_bytes(images)
    points = []
    for i in range(40):
        for j in range(40):
            x, y = 0.125 + 0.25 * i, 0.125 + 0.25 * j
            if 4 <= x < 5 and 4 <= y < 5:
                continue
            points.append((x, y, 0.0, (40, 30, 20)))
            if i % 8 == 0:
                points.append((x, y, 2.0, (20, 90, 20)))
    data = struct.pack("<Q", len(points))
    for ident, (x, y, z, rgb) in enumerate(points, 1):
        track = [(image, 0) for image in range(1, len(names) + 1)] if ident == 1 else []
        data += struct.pack("<QdddBBBdQ", ident, x, y, z, *rgb, 0.5, len(track))
        data += b"".join(struct.pack("<II", *view) for view in track)
    (root / "points3D.bin").write_bytes(data)
    return len(points)


def test_default_policy_is_the_qualified_december_17_policy() -> None:
    """The defaults are the rules that closed the flight-path holes on December 17."""
    assert DEFAULT_SEED_FILL_POLICY == {
        "lattice_m": 0.25,
        "minimum_gap_m": 0.45,
        "radius_m": 2.0,
        "minimum_neighbours": 8,
        "minimum_camera_views": 6,
        "image_margin_px": 16,
        "ground_percentile": 0.1,
        "colour_percentile": 0.25,
        "maximum_fill_fraction": 0.25,
    }


def test_fills_only_the_interior_hole_at_ground_height(tmp_path: Path) -> None:
    """The 1 m hole gets four ground seeds at its centre, and the open edges get none.

    The seeds are 0.25 m apart, so only the four lattice points at x and y 4.375 and 4.625
    are more than 0.45 m from every seed. The new points have no track, so the native audit
    keeps its observations and errors.
    """
    seeds = write_model(tmp_path / "model")
    report = fill_seed_holes(
        tmp_path / "model",
        source_to_world=IDENTITY,
        context_bounds=[-1, -1, 11, 11],
        image_splits=SPLITS,
    )
    assert report["added_points"] == 4
    assert sorted(f["world_m"][:2] for f in report["added"]) == [
        [4.375, 4.375],
        [4.375, 4.625],
        [4.625, 4.375],
        [4.625, 4.625],
    ]
    assert all(f["world_m"][2] == 0.0 and f["colour"] == [40, 30, 20] for f in report["added"])
    assert report["rejected_lattice_points"]["open_side"] > 0
    result = audit(tmp_path / "model")
    assert result["points"] == seeds + 4 and result["observations"] == 6
    assert result["radial_pixel_max"] < 1e-9


def test_needs_enough_training_cameras(tmp_path: Path) -> None:
    """A lattice point that fewer cameras see than the policy needs gets no seed."""
    write_model(tmp_path / "model")
    report = fill_seed_holes(
        tmp_path / "model",
        source_to_world=IDENTITY,
        context_bounds=[-1, -1, 11, 11],
        image_splits=SPLITS,
        minimum_camera_views=7,
    )
    assert report["added_points"] == 0
    assert report["rejected_lattice_points"]["few_cameras"] == 4


def test_world_frame_similarity_maps_back_to_the_model(tmp_path: Path) -> None:
    """With a scaled and shifted world frame, the new points land in the model frame.

    The model hole x 4..5, y 4..5 is world x 18..20, y 4..6 at height 1, with world seeds
    0.5 m apart. With a 0.5 m lattice and a 0.6 m gap, four lattice points qualify.
    """
    write_model(tmp_path / "model")
    scaled = [
        [2.0, 0.0, 0.0, 10.0],
        [0.0, 2.0, 0.0, -4.0],
        [0.0, 0.0, 2.0, 1.0],
        [0.0, 0.0, 0.0, 1.0],
    ]
    report = fill_seed_holes(
        tmp_path / "model",
        source_to_world=scaled,
        context_bounds=[8, -6, 32, 18],
        image_splits=SPLITS,
        lattice_m=0.5,
        minimum_gap_m=0.6,
        radius_m=4.0,
    )
    assert sorted(f["world_m"] for f in report["added"]) == [
        [18.75, 4.75, 1.0],
        [18.75, 5.25, 1.0],
        [19.25, 4.75, 1.0],
        [19.25, 5.25, 1.0],
    ]
    data = (tmp_path / "model/points3D.bin").read_bytes()
    (count,) = struct.unpack_from("<Q", data)
    # Point 1 has a six-image track (48 bytes), and every later point has none.
    added = [
        struct.unpack_from("<QdddBBBdQ", data, 8 + 51 * k + 48)
        for k in range(count - 4, count)
    ]
    assert sorted((row[1], row[2]) for row in added) == [
        (4.375, 4.375),
        (4.375, 4.625),
        (4.625, 4.375),
        (4.625, 4.625),
    ]
    assert all(abs(row[3]) < 1e-12 and row[-1] == 0 for row in added)
    assert added[0][0] == report["first_added_point_id"]


def test_refuses_a_transform_that_is_not_a_uniform_similarity(tmp_path: Path) -> None:
    """A sheared frame has no exact inverse for the lattice, so the step stops."""
    write_model(tmp_path / "model")
    sheared = [row[:] for row in IDENTITY]
    sheared[0][1] = 0.3
    with pytest.raises(ValueError, match="uniform similarity"):
        fill_seed_holes(
            tmp_path / "model",
            source_to_world=sheared,
            context_bounds=[-1, -1, 11, 11],
            image_splits=SPLITS,
        )


def test_refuses_a_fill_above_the_fraction_cap(tmp_path: Path) -> None:
    """A fill that adds more than maximum_fill_fraction of the seeds stops the step."""
    write_model(tmp_path / "model")
    before = (tmp_path / "model/points3D.bin").read_bytes()
    with pytest.raises(ValueError, match="Seed fill would add"):
        fill_seed_holes(
            tmp_path / "model",
            source_to_world=IDENTITY,
            context_bounds=[-1, -1, 11, 11],
            image_splits=SPLITS,
            maximum_fill_fraction=0.001,
        )
    assert (tmp_path / "model/points3D.bin").read_bytes() == before


def test_appends_the_new_points_to_the_text_model(tmp_path: Path) -> None:
    """points3D.txt gets one line per new point and a point count comment that matches."""
    seeds = write_model(tmp_path / "model")
    text = tmp_path / "model/points3D.txt"
    lines = [
        "# 3D point list with one line of data per point:\n",
        "#   POINT3D_ID, X, Y, Z, R, G, B, ERROR, TRACK[] as (IMAGE_ID, POINT2D_IDX)\n",
        f"# Number of points: {seeds}, mean track length: 0.00373\n",
        "1 0.125 0.125 0 40 30 20 0.5 1 0 2 0 3 0 4 0 5 0 6 0\n",
    ]
    lines += [f"{k} 1 1 0 40 30 20 0.5\n" for k in range(2, seeds + 1)]
    text.write_text("".join(lines))
    report = fill_seed_holes(
        tmp_path / "model",
        source_to_world=IDENTITY,
        context_bounds=[-1, -1, 11, 11],
        image_splits=SPLITS,
    )
    after = text.read_text().splitlines()
    mean = 6 / (seeds + 4)
    assert after[2] == f"# Number of points: {seeds + 4}, mean track length: {mean!r}"
    added = after[-4:]
    first = report["first_added_point_id"]
    assert [int(line.split()[0]) for line in added] == list(range(first, first + 4))
    assert all(
        len(line.split()) == 8 and line.split()[4:7] == ["40", "30", "20"] for line in added
    )
    assert len(after) == len(lines) + 4


def test_splits_from_names_read_the_held_out_prefix() -> None:
    """A file name that starts with eval_ is held out, in any folder, and the rest train."""
    names = ["view-01/eval_capture_010378.jpg", "view-01/capture_010379.jpg"]
    assert splits_from_names(names) == {
        "view-01/eval_capture_010378.jpg": "eval",
        "view-01/capture_010379.jpg": "train",
    }


def test_cli_reads_the_geometry_and_skips_held_out_views(tmp_path: Path) -> None:
    """The CLI counts only training views, takes policy overrides, and writes the report.

    With one of six views held out, five cameras see the hole. The default policy needs six
    and adds nothing. A policy that needs five adds the four seeds.
    """
    names = [*NAMES[:5], "eval_img_6.jpg"]
    geometry = tmp_path / "geometry.json"
    geometry.write_text(
        json.dumps({"source_to_world": IDENTITY, "context_bounds": [-1, -1, 11, 11]})
    )
    write_model(tmp_path / "strict", names)
    assert (
        main(
            [
                str(tmp_path / "strict"),
                "--geometry",
                str(geometry),
                "--output",
                str(tmp_path / "strict.json"),
            ]
        )
        == 0
    )
    strict = json.loads((tmp_path / "strict.json").read_text())
    assert strict["training_views"] == 5 and strict["added_points"] == 0
    write_model(tmp_path / "relaxed", names)
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"minimum_camera_views": 5}))
    assert (
        main(
            [
                str(tmp_path / "relaxed"),
                "--geometry",
                str(geometry),
                "--policy",
                str(policy),
                "--output",
                str(tmp_path / "relaxed.json"),
            ]
        )
        == 0
    )
    relaxed = json.loads((tmp_path / "relaxed.json").read_text())
    assert relaxed["added_points"] == 4
    assert relaxed["policy"] == {**DEFAULT_SEED_FILL_POLICY, "minimum_camera_views": 5}


def test_cli_rejects_an_unknown_policy_key(tmp_path: Path) -> None:
    """A misspelt policy key stops the CLI before the model changes."""
    write_model(tmp_path / "model")
    before = (tmp_path / "model/points3D.bin").read_bytes()
    geometry = tmp_path / "geometry.json"
    geometry.write_text(
        json.dumps({"source_to_world": IDENTITY, "context_bounds": [-1, -1, 11, 11]})
    )
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"minimum_camera_view": 5}))
    with pytest.raises(ValueError, match="minimum_camera_view"):
        main(
            [
                str(tmp_path / "model"),
                "--geometry",
                str(geometry),
                "--policy",
                str(policy),
                "--output",
                str(tmp_path / "report.json"),
            ]
        )
    assert (tmp_path / "model/points3D.bin").read_bytes() == before
