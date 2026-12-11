"""Verify spatial ownership and unchanged per-patch extent for complete-capture plans."""

from __future__ import annotations
import pytest
from ingestion.workflows.splat_patch_planning import build_patch_grid


def test_admission_replaces_with_supported_bank_and_preserves_split():
    """Replace an unsupported view with the first eligible, unrejected view of its split."""
    from ingestion.workflows.splat_patch_planning import revise_patch_views

    result = revise_patch_views(
        ["train_a.jpg", "train_b.jpg", "eval_a.jpg"],
        "train_a.jpg",
        {
            "parallel_train": ["train_a.jpg", "train_c.jpg"],
            "perpendicular_train": ["train_d.jpg"],
            "parallel_eval": ["eval_b.jpg"],
        },
        rejected_images={"train_c.jpg"},
        eligible_images={"train_b.jpg", "train_d.jpg", "eval_a.jpg", "eval_b.jpg"},
    )
    assert result["image_names"] == ["eval_a.jpg", "train_b.jpg", "train_d.jpg"]
    assert result["replacement"] == "train_d.jpg" and result["action"] == "replace"


def test_admission_can_remove_unsupported_extra_view_without_lowering_support_rules():
    """Drop an unsupported view with no replacement only while its split is above the floor."""
    from ingestion.workflows.splat_patch_planning import revise_patch_views

    names = ["train_" + str(i) + ".jpg" for i in range(33)] + [
        "eval_" + str(i) + ".jpg" for i in range(4)
    ]
    result = revise_patch_views(
        names,
        "train_0.jpg",
        {"capture_train": names[:33], "capture_eval": names[33:]},
        rejected_images=set(),
        eligible_images=set(names),
        allow_reduction=True,
    )
    assert result["replacement"] is None and result["action"] == "remove_unsupported"
    assert result["counts"] == {"train": 32, "eval": 4}


def test_boundary_admission_can_keep_one_supported_heldout_without_changing_training():
    """Drop held-out views down to a floor of one and keep every training view."""
    from ingestion.workflows.splat_patch_planning import revise_patch_views

    training = ["train_" + str(i) + ".jpg" for i in range(32)]
    names = [*training, "eval_a.jpg", "eval_b.jpg"]
    result = revise_patch_views(
        names,
        "eval_a.jpg",
        {"capture_train": training, "capture_eval": names[-2:]},
        rejected_images=set(),
        eligible_images=set(names),
        allow_reduction=True,
        minimum_eval_views=1,
    )
    assert result["counts"] == {"train": 32, "eval": 1}
    assert set(training) <= set(result["image_names"])


@pytest.mark.parametrize(
    "allow_reduction,split", [(False, "train"), (True, "train"), (True, "eval")]
)
def test_admission_holds_when_replacement_would_violate_cohort_policy(allow_reduction, split):
    """Fail when no replacement exists and removal is off or would breach the split floor."""
    from ingestion.workflows.splat_patch_planning import revise_patch_views

    names = ["train_" + str(i) + ".jpg" for i in range(32)] + [
        "eval_" + str(i) + ".jpg" for i in range(4)
    ]
    with pytest.raises(ValueError, match="No supported replacement"):
        revise_patch_views(
            names,
            split + "_0.jpg",
            {"capture_train": names[:32], "capture_eval": names[32:]},
            rejected_images=set(),
            eligible_images=set(names),
            allow_reduction=allow_reduction,
        )


def test_complete_extent_has_no_gaps_or_double_owned_seams():
    """Give each domain point to exactly one tile, each with the full training extent."""
    plan = build_patch_grid([0, 0, 40, 20], training_extent=[20, 20], overlap=0.5)
    assert len(plan["tiles"]) == 8
    assert plan["training_extent"] == [20, 20]
    for x in [0, 5, 10, 15, 20, 30, 39.99, 40]:
        for y in [0, 5, 10, 15, 20]:
            owners = []
            for tile in plan["tiles"]:
                x0, y0, x1, y1 = tile["bounds"]
                if (
                    x0 <= x
                    and (x < x1 or tile["last_x"] and x == x1)
                    and y0 <= y
                    and (y < y1 or tile["last_y"] and y == y1)
                ):
                    owners.append(tile["id"])
            assert len(owners) == 1, (x, y, owners)
    assert all(t["context_bounds"][2] - t["context_bounds"][0] == 20 for t in plan["tiles"])
    assert all(t["context_bounds"][3] - t["context_bounds"][1] == 20 for t in plan["tiles"])


@pytest.mark.parametrize("extent,overlap", [([0, 20], 0.5), ([20, 20], 1), ([20, 20], -0.1)])
def test_invalid_grid_is_rejected_before_allocating_workers(extent, overlap):
    """Reject a nonpositive training extent or an overlap that is negative or not below one."""
    with pytest.raises(ValueError):
        build_patch_grid([0, 0, 40, 20], training_extent=extent, overlap=overlap)


def test_decimal_grid_has_no_roundoff_sliver_or_gap():
    """Plan no extra sliver tile and no gap when decimal bounds carry float roundoff."""
    plan = build_patch_grid([0, 0, 0.30000000000000004, 0.1], training_extent=[0.2, 0.2])
    assert len(plan["tiles"]) == 3
    assert all(t["bounds"][2] > t["bounds"][0] for t in plan["tiles"])
    assert plan["tiles"][-1]["bounds"][2] == 0.30000000000000004
    assert all(
        a["bounds"][2] == b["bounds"][0] for a, b in zip(plan["tiles"], plan["tiles"][1:])
    )


def test_training_selection_preserves_sparse_region_geometry_beside_dense_features(tmp_path):
    """Choose training views that keep sparse regions supported, and report coverage loss."""
    import struct
    from collections import Counter
    import numpy as np
    from ingestion.workflows.splat_colmap_inputs import point_tracks
    from ingestion.workflows.splat_patch_planning import select_patch_views

    # Four feature-rich views compete with three mutually necessary sparse-region views.
    centers = (
        [(2, y, -5) for y in [-2, -1, 1, 2]]
        + [(8, y, -5) for y in [-0.2, 0, 0.2]]
        + [(x, 0, -5) for x in [1, 3, 7, 9]]
    )
    names = [f"train_{i}.jpg" if i <= 7 else f"eval_{i}.jpg" for i in range(1, 12)]
    features = {i: [] for i in range(1, 12)}
    points = []
    for index in range(1060):
        dense = index < 1000
        xyz = (1 + (index % 20) / 10 if dense else 7 + (index % 8) / 5, 1 + (index % 7) / 4, 0)
        observers = [*([1, 2, 3, 4] if dense else [5, 6, 7]), 8, 9, 10, 11]
        tracks = []
        for ident in observers:
            tracks.append((ident, len(features[ident])))
            center = centers[ident - 1]
            features[ident].append(
                (
                    500 + 100 * (xyz[0] - center[0]) / 5,
                    500 + 100 * (xyz[1] - center[1]) / 5,
                    index + 1,
                )
            )
        points.append((index + 1, xyz, tracks))
    with (tmp_path / "images.bin").open("wb") as stream:
        stream.write(struct.pack("<Q", len(centers)))
        for ident, (center, name) in enumerate(zip(centers, names), 1):
            stream.write(
                struct.pack("<IdddddddI", ident, 1, 0, 0, 0, *[-v for v in center], 1)
            )
            stream.write(name.encode() + b"\0" + struct.pack("<Q", len(features[ident])))
            for feature in features[ident]:
                stream.write(struct.pack("<ddq", *feature))
    with (tmp_path / "points3D.bin").open("wb") as stream:
        stream.write(struct.pack("<Q", len(points)))
        for ident, xyz, tracks in points:
            stream.write(
                struct.pack("<QdddBBBdQ", ident, *xyz, 128, 128, 128, 0.5, len(tracks))
            )
            for track in tracks:
                stream.write(struct.pack("<II", *track))
    frames = [
        {"image": name, "split": "train" if name.startswith("train_") else "eval"}
        for name in names
    ]
    grid = build_patch_grid([0, 0, 10, 5], training_extent=[20, 10])
    result = select_patch_views(
        tmp_path,
        frames,
        grid,
        np.eye(4).tolist(),
        train_views=6,
        eval_views=4,
        minimum_train_views=6,
    )
    tile = result["tiles"][0]
    selected = {
        names.index(name) + 1 for name in tile["image_names"] if name.startswith("train_")
    }
    assert len(selected & {1, 2, 3, 4}) >= 3
    assert {5, 6, 7} <= selected
    # Check the real admission prerequisite, rather than a particular ranking order.
    supported = Counter(
        "dense" if xyz[0] < 5 else "sparse"
        for xyz, observed in point_tracks(tmp_path)
        if len(set(observed) & selected) >= 3
    )
    assert supported == {"dense": 1000, "sparse": 60}
    assert tile["counts"] == {"train": 6, "eval": 4}
    assert not tile["holds"]
    coverage = tile["estimated_training_coverage"]
    assert coverage["reference_points"] == coverage["supported_points"] == 1060
    assert coverage["supported_fraction"] == pytest.approx(1)
    assert coverage["spatially_balanced_fraction"] == pytest.approx(1)
    assert coverage["native_admission_required"] is True

    # A budget that cannot support both regions must report the loss of coverage.
    limited = select_patch_views(
        tmp_path, frames, grid, np.eye(4).tolist(), train_views=3, minimum_train_views=3
    )["tiles"][0]
    assert limited["counts"] == {"train": 3, "eval": 4}
    assert limited["estimated_training_coverage"]["supported_points"] < 1060
    assert limited["estimated_training_coverage"]["spatially_balanced_fraction"] < 1

    # A context with no points retains explicit holds rather than an empty-array failure.
    empty = select_patch_views(
        tmp_path,
        frames,
        build_patch_grid([100, 100, 110, 105], training_extent=[20, 10]),
        np.eye(4).tolist(),
    )["tiles"][0]
    assert empty["counts"] == {"train": 0, "eval": 0}
    assert "insufficient_training_seed_support" in empty["holds"]
    assert empty["estimated_training_coverage"]["supported_fraction"] == 0


@pytest.mark.parametrize(
    "settings",
    [
        {"train_views": 0},
        {"eval_views": True},
        {"minimum_point_training_views": 2.5},
        {"coverage_cells_per_core": -1},
    ],
)
def test_invalid_selection_settings_fail_before_reading_native_files(tmp_path, settings):
    """Reject a nonpositive or non-integer view setting before reading the native model."""
    from ingestion.workflows.splat_patch_planning import select_patch_views

    with pytest.raises(ValueError, match="Positive integer"):
        select_patch_views(tmp_path, [], {}, [], **settings)
