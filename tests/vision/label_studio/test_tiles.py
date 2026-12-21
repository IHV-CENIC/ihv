"""Check the tile grid that splits drone frames for instance annotation and training."""

from __future__ import annotations

import pytest

from vision.label_studio import tiles


def test_a_drone_frame_axis_gets_overlapping_tiles_that_end_at_the_edge() -> None:
    """Tiles step by size minus overlap, and the last tile ends at the frame edge."""
    assert tiles.tile_origins(5280) == [0, 768, 1536, 2304, 3072, 3840, 4256]
    assert tiles.tile_origins(3956) == [0, 768, 1536, 2304, 2932]


def test_an_axis_no_longer_than_one_tile_gets_one_tile() -> None:
    """A short axis keeps one tile at the origin, as long as the axis."""
    assert tiles.tile_origins(1024) == [0]
    assert tiles.tile_origins(600) == [0]
    assert tiles.tile_boxes(600, 2000)[:2] == [(0, 0, 600, 1024), (0, 768, 600, 1024)]


def test_tiles_cover_every_pixel_of_an_m3m_frame() -> None:
    """The 35 tiles of a 5280 by 3956 frame cover it with no gap and stay inside it."""
    boxes = tiles.tile_boxes(5280, 3956)
    assert len(boxes) == 35
    covered = [[False] * 3956 for _ in range(5280)]
    for x, y, width, height in boxes:
        assert x + width <= 5280 and y + height <= 3956
        for column in range(x, x + width):
            covered[column][y : y + height] = [True] * height
    assert all(all(column) for column in covered)


def test_a_tile_name_keeps_its_frame_and_offset() -> None:
    """The name carries the frame stem and offset, so labels map back to the frame."""
    assert tiles.tile_name("DJI_0062_D_point35", 4256, 768) == (
        "DJI_0062_D_point35_x4256_y0768.jpg"
    )


def test_an_overlap_as_large_as_the_tile_is_refused() -> None:
    """The stride must be positive, or the grid would never advance."""
    with pytest.raises(ValueError, match="overlap"):
        tiles.tile_origins(5280, size=512, overlap=512)
