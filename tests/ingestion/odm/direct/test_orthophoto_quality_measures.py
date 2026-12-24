"""Measure enclosed holes, row directions, and co-registration on synthetic rasters."""

from __future__ import annotations

import numpy as np
import pytest

from ingestion.odm.direct.orthophoto_quality_measures import (
    HOLE_FLAG_M2,
    Coregistration,
    HoleSummary,
    axial_stats,
    coregister,
    enclosed_holes,
    hole_grid,
    holes_by_block,
    row_directions,
)
from tests.support.orthophoto_raster_support import rotated, rows, texture

RES_M = 0.25
SHAPE = (480, 480)


def _ground(bearing_deg: float = 20.0) -> np.ndarray:
    """Return 120 m of ground texture with rows every 2.5 m along a bearing."""

    return 0.5 * texture(SHAPE) + rows(SHAPE, 10, bearing_deg)


def test_enclosed_holes_skip_edge_gaps_and_holes_below_one_square_metre() -> None:
    """Only invalid areas that valid cells enclose, and at least 1 m², are holes."""

    valid = np.ones((200, 200), dtype=bool)
    valid[:, :10] = False
    valid[50:60, 50:60] = False
    valid[100:101, 100:102] = False
    cells, step = hole_grid(valid, 0.1)

    labels = enclosed_holes(cells, (0.1 * step) ** 2)

    assert step == 5
    assert labels.max() == 1
    assert np.count_nonzero(labels) == 4
    assert labels[10:12, 10:12].tolist() == [[1, 1], [1, 1]]


def test_hole_grid_marks_a_cell_with_any_invalid_pixel() -> None:
    """A 0.5 m cell is valid only when each of its pixels is valid."""

    valid = np.ones((10, 10), dtype=bool)
    valid[7, 2] = False

    cells, step = hole_grid(valid, 0.1)

    assert step == 5
    assert cells.tolist() == [[True, True], [False, True]]


def test_holes_split_by_block_with_parts_of_a_crossing_hole_on_each_side() -> None:
    """A hole that crosses a block edge counts in the block and outside with its parts."""

    holes = np.zeros((20, 20), dtype=np.int32)
    holes[2:6, 2:6] = 1
    holes[10:14, 8:12] = 2
    holes[16:18, 16:18] = 3
    blocks = np.zeros((20, 20), dtype=np.int32)
    blocks[:, :10] = 1

    summary = holes_by_block(holes, blocks, 0.25, 2)

    assert summary[1] == HoleSummary(count=2, m2=6.0, largest_m2=4.0)
    assert summary[0] == HoleSummary(count=2, m2=3.0, largest_m2=2.0)
    assert summary[2] == HoleSummary(count=0, m2=0.0, largest_m2=0.0)


def test_only_a_hole_part_above_ten_square_metres_flags_a_block() -> None:
    """The hole flag keeps the 10 m² limit of the first sweep for the part inside a block."""

    assert not HoleSummary(count=3, m2=25.0, largest_m2=HOLE_FLAG_M2).flagged
    assert HoleSummary(count=1, m2=10.5, largest_m2=10.5).flagged


@pytest.mark.parametrize("bearing", [20.0, 35.0, -30.0])
def test_row_direction_reads_the_bearing_of_straight_rows(bearing: float) -> None:
    """Each tile of straight rows gives their bearing in degrees east of north."""

    band = _ground(bearing).astype(np.float32)
    directions = row_directions(
        band, np.ones(SHAPE, dtype=bool), np.ones(SHAPE, np.uint8), RES_M
    )

    stats = axial_stats(directions[1])

    assert stats["tiles"] == 16
    assert abs(stats["mean"] - bearing) < 1.5
    assert stats["rms"] < 0.5


def test_row_direction_skips_tiles_with_gaps_or_outside_one_block() -> None:
    """A tile with over 2% invalid pixels, or under 90% in one block, gives no direction."""

    band = _ground().astype(np.float32)
    valid = np.ones(SHAPE, dtype=bool)
    valid[:120, :120] = False
    labels = np.ones(SHAPE, dtype=np.uint8)
    labels[:, 360:] = 0
    labels[130:230, 120:240] = 2

    directions = row_directions(band, valid, labels, RES_M)

    assert len(directions[1]) == 16 - 4 - 1 - 1
    assert 2 not in directions


def test_coregistration_recovers_a_known_shift_without_a_flag() -> None:
    """A map moved 1 m east and 0.5 m south shows that shift and no rotation."""

    reference = _ground()
    candidate = np.roll(reference, (2, 4), axis=(0, 1))
    valid = np.ones(SHAPE, dtype=bool)

    fit = coregister(reference, valid, candidate, valid, RES_M)

    assert fit is not None
    assert fit.windows == 9
    assert fit.shift_east_m == pytest.approx(1.0, abs=0.05)
    assert fit.shift_north_m == pytest.approx(-0.5, abs=0.05)
    assert abs(fit.rotation_deg) < 0.05
    assert fit.misfit_m < 0.05
    assert not fit.flagged


def test_coregistration_recovers_the_two_degree_self_test_and_flags_it() -> None:
    """A 2° turn reads as 2° within 0.1°, as the self-test on a real map read 2.05°."""

    reference = _ground()
    candidate, covered = rotated(reference, 2.0)

    fit = coregister(reference, np.ones(SHAPE, dtype=bool), candidate, covered, RES_M)

    assert fit is not None
    assert fit.rotation_deg == pytest.approx(2.0, abs=0.1)
    assert fit.misfit_m < 0.2
    assert fit.flagged


def test_coregistration_flags_a_five_degree_turn() -> None:
    """A 5° turn flags, by its rotation or, when it breaks correlation, by its misfit."""

    reference = _ground()
    candidate, covered = rotated(reference, 5.0)

    fit = coregister(reference, np.ones(SHAPE, dtype=bool), candidate, covered, RES_M)

    assert fit is not None
    assert fit.flagged


def test_rows_turned_in_place_change_the_direction_but_not_the_geometry() -> None:
    """Rows that turn 15° on unchanged ground move the row direction and flag nothing."""

    ground = 0.5 * texture(SHAPE)
    reference, candidate = ground + rows(SHAPE, 10, 20), ground + rows(SHAPE, 10, 35)
    reference += 0.1 * texture(SHAPE, seed=7)
    candidate += 0.1 * texture(SHAPE, seed=11)
    valid, labels = np.ones(SHAPE, dtype=bool), np.ones(SHAPE, dtype=np.uint8)

    before = axial_stats(row_directions(reference.astype(np.float32), valid, labels, RES_M)[1])
    after = axial_stats(row_directions(candidate.astype(np.float32), valid, labels, RES_M)[1])
    fit = coregister(reference, valid, candidate, valid, RES_M)

    assert after["mean"] - before["mean"] == pytest.approx(15.0, abs=2.0)
    assert fit is not None
    assert abs(fit.rotation_deg) < 0.1
    assert fit.misfit_m < 0.1
    assert not fit.flagged


def test_coregistration_needs_three_windows_that_both_maps_cover() -> None:
    """A block that the maps share in fewer than three windows gives no fit."""

    reference = _ground()
    valid = np.zeros(SHAPE, dtype=bool)
    valid[:, :160] = True
    two_windows = valid.copy()
    two_windows[320:, :] = False

    assert coregister(reference, valid, reference, valid, RES_M) is not None
    assert coregister(reference, two_windows, reference, two_windows, RES_M) is None


def test_geometry_flags_follow_the_rotation_and_misfit_limits() -> None:
    """A rotation over 1° or a misfit over 1 m flags, and a shift alone never does."""

    def fit(rotation: float, misfit: float) -> Coregistration:
        """Return a fit with a large shift and the given rotation and misfit."""

        return Coregistration(5.0, -4.0, rotation, misfit, 9)

    assert not fit(1.0, 1.0).flagged
    assert fit(-1.1, 0.0).flagged
    assert fit(0.0, 1.2).flagged
