"""Measure enclosed holes, row directions, and co-registration on orthophoto rasters.

``orthophoto_quality_review`` reads the maps and calls these array functions. They read no
file, so the tests can give them synthetic rasters.

- A hole is an invalid area that does not touch the edge of the render, so valid pixels
  enclose it. Holes are found on a ``HOLE_RES_M`` grid and count from ``HOLE_MIN_M2``. Each
  hole cell goes to the block label of its centre, or to 0 outside every block. Holes only
  matter inside vineyard blocks. A hole outside every block is an area that we never meant to
  capture, so it is reported apart and never flagged.
- Co-registration compares one block of two maps on the same grid. Phase correlation gives
  the shift in each window of a 3 x 3 grid, and a three-point parabola refines each peak to a
  fraction of a pixel. A least-squares fit of one shift and one small rotation leaves a misfit,
  the RMS of the window shifts that it does not explain.
- The row direction of a tile comes from the gradient structure tensor. It follows the ground
  texture (canopy, shadows, season) as much as the geometry. On December 23, 2026, maps whose
  row directions differed by 13.6° to 19.1° on one block lined up within 0.3 m with at most
  0.1° of rotation. So the direction is a diagnostic, never a flag.

A block is flagged for a hole part above ``HOLE_FLAG_M2`` inside it, the limit of the first
sweep. It is flagged for a rotation above ``MAX_ROTATION_DEG`` or a misfit above
``MAX_MISFIT_M`` against a reference map. On a real map the self-test of the method recovered a
2° rotation as 2.05°. A 5° rotation broke the correlation but left a misfit of 3.66 m. So 1° is
ten times the largest rotation of the real pairs and half the self-test angle, and 1 m is more
than three times their 0.3 m spread. A larger rotation shows as misfit when it breaks the
correlation. A shift alone is reported and not flagged.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math
from typing import Any

import numpy as np
import numpy.typing as npt
from rasterio.features import rasterize, shapes  # type: ignore[import-untyped]

TILE_M = 30.0
TILE_VALID_MIN = 0.98
BLOCK_SHARE_MIN = 0.9
COHERENCE_MIN = 0.2
HOLE_RES_M = 0.5
HOLE_MIN_M2 = 1.0
HOLE_FLAG_M2 = 10.0
COREG_GRID = 3
COREG_VALID_MIN = 0.6
COREG_WINDOW_MIN_PX = 32
COREG_MIN_WINDOWS = 3
MAX_ROTATION_DEG = 1.0
MAX_MISFIT_M = 1.0

FloatArray = npt.NDArray[np.float32]
BoolArray = npt.NDArray[np.bool_]
IntArray = npt.NDArray[np.int32]


@dataclass(frozen=True)
class HoleSummary:
    """The holes that reach into one area: their count, area, and largest part, in m²."""

    count: int
    m2: float
    largest_m2: float

    @property
    def flagged(self) -> bool:
        """Return whether one hole part exceeds the flag limit inside a block."""

        return self.largest_m2 > HOLE_FLAG_M2


@dataclass(frozen=True)
class Coregistration:
    """The fit that carries the reference block onto the reviewed block.

    Attributes:
        shift_east_m: Shift of the reviewed map to the east, in metres.
        shift_north_m: Shift of the reviewed map to the north, in metres.
        rotation_deg: Counterclockwise rotation of the reviewed map, in degrees.
        misfit_m: RMS of the window shifts that the fit leaves, in metres.
        windows: Number of windows that both maps cover.
    """

    shift_east_m: float
    shift_north_m: float
    rotation_deg: float
    misfit_m: float
    windows: int

    @property
    def flagged(self) -> bool:
        """Return whether the maps disagree in geometry beyond the self-test limits."""

        return abs(self.rotation_deg) > MAX_ROTATION_DEG or self.misfit_m > MAX_MISFIT_M


def tile_direction(gx: npt.NDArray[Any], gy: npt.NDArray[Any]) -> tuple[float | None, float]:
    """Return the row direction in degrees east of north and the coherence of one tile."""

    jxx, jyy, jxy = float((gx * gx).sum()), float((gy * gy).sum()), float((gx * gy).sum())
    if jxx + jyy <= 0:
        return None, 0.0
    along = 0.5 * math.atan2(2 * jxy, jxx - jyy) + math.pi / 2
    bearing = math.degrees(math.atan2(math.cos(along), -math.sin(along)))
    return (bearing + 90.0) % 180.0 - 90.0, math.hypot(jxx - jyy, 2 * jxy) / (jxx + jyy)


def axial_stats(angles: Sequence[float]) -> dict[str, float | int]:
    """Return the axial mean and the RMS, p95, and maximum deviation of row directions."""

    values = np.asarray(angles, dtype=float)
    doubled = np.radians(values * 2.0)
    mean = 0.5 * math.degrees(math.atan2(np.sin(doubled).mean(), np.cos(doubled).mean()))
    deviation = (values - mean + 90.0) % 180.0 - 90.0
    return {
        "mean": round(mean, 2),
        "rms": round(float(np.sqrt((deviation**2).mean())), 2),
        "p95": round(float(np.percentile(np.abs(deviation), 95)), 2),
        "max": round(float(np.abs(deviation).max()), 2),
        "tiles": len(values),
    }


def row_directions(
    band: FloatArray, valid: BoolArray, labels: npt.NDArray[Any], res_m: float
) -> dict[int, list[float]]:
    """Return the row directions of the counted ``TILE_M`` tiles of each block label.

    A tile counts when at most 2% of it is invalid and at least 90% of it lies in one block,
    and its coherence reaches ``COHERENCE_MIN``. A 3 x 3 box filter evens out pixel noise
    before the gradients. Each tile takes 2 pixels more on each side, so the values match a
    filter and ``np.gradient`` over the whole map without whole-map arrays.
    """

    height, width = band.shape
    tile = max(8, int(round(TILE_M / res_m)))
    found: dict[int, list[float]] = {}
    for y in range(0, height - tile + 1, tile):
        for x in range(0, width - tile + 1, tile):
            if valid[y : y + tile, x : x + tile].mean() < TILE_VALID_MIN:
                continue
            ids, counts = np.unique(labels[y : y + tile, x : x + tile], return_counts=True)
            top = int(ids[counts.argmax()])
            if top == 0 or counts.max() < BLOCK_SHARE_MIN * tile * tile:
                continue
            r0, r1 = max(0, y - 2), min(height, y + tile + 2)
            c0, c1 = max(0, x - 2), min(width, x + tile + 2)
            padded = np.pad(band[r0:r1, c0:c1], 1, mode="edge")
            h, w = r1 - r0, c1 - c0
            smooth = np.zeros((h, w), dtype=np.float32)
            for dy in range(3):
                for dx in range(3):
                    smooth += padded[dy : dy + h, dx : dx + w]
            g0, g1 = max(0, y - 1), min(height, y + tile + 1)
            h0, h1 = max(0, x - 1), min(width, x + tile + 1)
            gy, gx = (
                np.asarray(gradient)
                for gradient in np.gradient(smooth[g0 - r0 : g1 - r0, h0 - c0 : h1 - c0] / 9.0)
            )
            rows, cols = slice(y - g0, y - g0 + tile), slice(x - h0, x - h0 + tile)
            direction, coherence = tile_direction(gx[rows, cols], gy[rows, cols])
            if direction is not None and coherence >= COHERENCE_MIN:
                found.setdefault(top, []).append(direction)
    return found


def hole_grid(valid: BoolArray, res_m: float) -> tuple[BoolArray, int]:
    """Return the valid cells of the ``HOLE_RES_M`` grid and the cell size in pixels.

    A cell is valid only when each of its pixels is valid.
    """

    step = max(1, int(round(HOLE_RES_M / res_m)))
    height, width = valid.shape[0] // step * step, valid.shape[1] // step * step
    cells = valid[:height, :width].reshape(height // step, step, width // step, step)
    return cells.all(axis=(1, 3)), step


def enclosed_holes(valid_cells: BoolArray, cell_m2: float) -> IntArray:
    """Label the enclosed holes of the hole grid, with 0 outside every hole.

    A hole is a 4-connected group of invalid cells that does not touch the edge of the grid
    and covers ``HOLE_MIN_M2``.
    """

    invalid = (~valid_cells).astype(np.uint8)
    enclosed = []
    for geometry, _ in shapes(invalid, mask=invalid.astype(bool), connectivity=4):
        ring = np.asarray(geometry["coordinates"][0])
        if (
            ring[:, 0].min() > 0
            and ring[:, 1].min() > 0
            and ring[:, 0].max() < invalid.shape[1]
            and ring[:, 1].max() < invalid.shape[0]
        ):
            enclosed.append(geometry)
    if not enclosed:
        return np.zeros(invalid.shape, dtype=np.int32)
    # The rings follow cell edges, so each cell centre falls clearly in or out.
    labels = rasterize(
        ((geometry, index) for index, geometry in enumerate(enclosed, start=1)),
        out_shape=invalid.shape,
        fill=0,
        dtype="int32",
    )
    kept = np.bincount(labels.ravel(), minlength=len(enclosed) + 1) * cell_m2 >= HOLE_MIN_M2
    kept[0] = False
    relabel = np.zeros(len(kept), dtype=np.int32)
    relabel[kept] = np.arange(1, int(kept.sum()) + 1, dtype=np.int32)
    return relabel[labels]


def holes_by_block(
    hole_labels: IntArray, block_labels: npt.NDArray[Any], cell_m2: float, blocks: int
) -> dict[int, HoleSummary]:
    """Split the hole cells by block label, 0 for cells outside every block.

    A hole that crosses a block edge counts in each area that it reaches, with its part there.
    Each label from 0 to ``blocks`` gets a summary, also without holes.
    """

    inside = hole_labels > 0
    keys = hole_labels[inside].astype(np.int64) * (blocks + 1) + block_labels[inside]
    pairs, cells = np.unique(keys, return_counts=True)
    owners = pairs % (blocks + 1)
    result = {}
    for block in range(blocks + 1):
        parts = cells[owners == block] * cell_m2
        result[block] = HoleSummary(
            count=len(parts),
            m2=round(float(parts.sum()), 2),
            largest_m2=round(float(parts.max(initial=0.0)), 2),
        )
    return result


def _tapered(values: FloatArray, valid: BoolArray) -> FloatArray:
    """Fill invalid pixels with the valid mean, standardize, and taper with a Hann window."""

    filled = np.where(valid, values, values[valid].mean())
    filled = (filled - filled.mean()) / (filled.std() + 1e-6)
    taper = np.outer(np.hanning(filled.shape[0]), np.hanning(filled.shape[1]))
    return (filled * taper).astype(np.float32)


def phase_shift(reference: FloatArray, candidate: FloatArray) -> tuple[float, float]:
    """Return the shift of ``candidate`` against ``reference`` in pixels, columns then rows.

    A three-point parabola through the correlation peak gives each axis a fraction of a pixel.
    """

    spectrum = np.fft.fft2(candidate) * np.conj(np.fft.fft2(reference))
    surface = np.fft.ifft2(spectrum / (np.abs(spectrum) + 1e-9)).real
    height, width = surface.shape
    row, col = (int(value) for value in np.unravel_index(np.argmax(surface), surface.shape))

    def refine(before: float, peak: float, after: float) -> float:
        """Return the vertex offset of a parabola through three samples, or 0 without one."""

        curve = before - 2 * peak + after
        return 0.0 if curve >= 0 else 0.5 * (before - after) / curve

    drow = refine(surface[row - 1, col], surface[row, col], surface[(row + 1) % height, col])
    dcol = refine(surface[row, col - 1], surface[row, col], surface[row, (col + 1) % width])
    row -= height if row > height // 2 else 0
    col -= width if col > width // 2 else 0
    return col + dcol, row + drow


def coregister(
    reference: FloatArray,
    reference_valid: BoolArray,
    candidate: FloatArray,
    candidate_valid: BoolArray,
    res_m: float,
) -> Coregistration | None:
    """Fit one shift and one small rotation to the window shifts of two co-located rasters.

    Both rasters cover the same ground on the same grid, north up. A window counts when both
    rasters are valid on ``COREG_VALID_MIN`` of it.

    Returns:
        The fit, or None when fewer than ``COREG_MIN_WINDOWS`` windows count.
    """

    height, width = reference.shape
    points = []
    for gy in range(COREG_GRID):
        for gx in range(COREG_GRID):
            rows = slice(gy * height // COREG_GRID, (gy + 1) * height // COREG_GRID)
            cols = slice(gx * width // COREG_GRID, (gx + 1) * width // COREG_GRID)
            if min(rows.stop - rows.start, cols.stop - cols.start) < COREG_WINDOW_MIN_PX:
                continue
            seen_a, seen_b = reference_valid[rows, cols], candidate_valid[rows, cols]
            if seen_a.mean() < COREG_VALID_MIN or seen_b.mean() < COREG_VALID_MIN:
                continue
            dcol, drow = phase_shift(
                _tapered(reference[rows, cols], seen_a),
                _tapered(candidate[rows, cols], seen_b),
            )
            east = (cols.start + cols.stop) / 2 * res_m
            north = -(rows.start + rows.stop) / 2 * res_m
            points.append((east, north, dcol * res_m, -drow * res_m))
    if len(points) < COREG_MIN_WINDOWS:
        return None
    table = np.asarray(points)
    east_offset = table[:, 0] - table[:, 0].mean()
    north_offset = table[:, 1] - table[:, 1].mean()
    # A small rotation t moves a point at (x, y) by (-t y, t x).
    design = np.zeros((2 * len(table), 3))
    design[0::2, 0], design[0::2, 2] = 1.0, -north_offset
    design[1::2, 1], design[1::2, 2] = 1.0, east_offset
    shifts = table[:, 2:].ravel()
    solution, *_ = np.linalg.lstsq(design, shifts, rcond=None)
    residual = shifts - design @ solution
    # Adding 0.0 turns a rounded -0.0 into 0.0.
    return Coregistration(
        shift_east_m=round(float(solution[0]), 3) + 0.0,
        shift_north_m=round(float(solution[1]), 3) + 0.0,
        rotation_deg=round(math.degrees(float(solution[2])), 3) + 0.0,
        misfit_m=round(float(np.sqrt((residual**2).mean())), 3),
        windows=len(table),
    )


__all__ = [
    "Coregistration",
    "HoleSummary",
    "axial_stats",
    "coregister",
    "enclosed_holes",
    "hole_grid",
    "holes_by_block",
    "phase_shift",
    "row_directions",
    "tile_direction",
]
