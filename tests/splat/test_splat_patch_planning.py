"""Verify spatial ownership and unchanged per-patch extent for complete-capture plans."""

from __future__ import annotations
import pytest
from ingestion.workflows.splat_patch_planning import build_patch_grid


def test_admission_replaces_with_supported_bank_and_preserves_split():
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
    with pytest.raises(ValueError):
        build_patch_grid([0, 0, 40, 20], training_extent=extent, overlap=overlap)


def test_decimal_grid_has_no_roundoff_sliver_or_gap():
    plan = build_patch_grid([0, 0, 0.30000000000000004, 0.1], training_extent=[0.2, 0.2])
    assert len(plan["tiles"]) == 3
    assert all(t["bounds"][2] > t["bounds"][0] for t in plan["tiles"])
    assert plan["tiles"][-1]["bounds"][2] == 0.30000000000000004
    assert all(
        a["bounds"][2] == b["bounds"][0] for a, b in zip(plan["tiles"], plan["tiles"][1:])
    )
