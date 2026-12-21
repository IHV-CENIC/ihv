"""Split drone frames into overlapping square tiles for leaf and grape cluster instances.

SAM3 resizes each image to 1,008 px. On a 5,280 by 3,956 M3M frame, a click then outlines a
canopy patch, not one leaf, and a small cluster shrinks to one mask pixel at a training size of
640 px. A 1,024 px tile reaches SAM3 and training at almost full resolution. Tiles overlap by
256 px, so an instance cut by one tile edge is whole in its neighbor, and the last tile of each
axis ends at the frame edge.
"""

from __future__ import annotations

TILE = 1024
OVERLAP = 256


def tile_origins(length: int, size: int = TILE, overlap: int = OVERLAP) -> list[int]:
    """Return the start offsets of the tiles along one axis of the given length.

    Raises:
        ValueError: The overlap is not smaller than the tile, so the grid cannot advance.
    """
    if overlap >= size:
        raise ValueError(f"The overlap {overlap} must be smaller than the tile size {size}")
    if length <= size:
        return [0]
    return [*range(0, length - size, size - overlap), length - size]


def tile_boxes(
    width: int, height: int, size: int = TILE, overlap: int = OVERLAP
) -> list[tuple[int, int, int, int]]:
    """Return ``(x, y, width, height)`` of each tile of a frame, row by row."""
    return [
        (x, y, min(size, width), min(size, height))
        for y in tile_origins(height, size, overlap)
        for x in tile_origins(width, size, overlap)
    ]


def tile_name(stem: str, x: int, y: int) -> str:
    """Return the JPEG name of one tile, with its frame stem and pixel offset."""
    return f"{stem}_x{x:04d}_y{y:04d}.jpg"
