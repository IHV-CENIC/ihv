"""Verify spatial ownership and unchanged per-patch extent for complete-capture plans."""

from __future__ import annotations
import pytest
from ingestion.workflows.splat_patch_planning import build_patch_grid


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
