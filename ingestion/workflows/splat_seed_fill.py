"""Add ground seed points to the seed gaps that training cameras see well.

Splatfacto only clones and splits the Gaussians that it starts with, so ground far from any
seed point can stay empty. Under the drone flight paths this happens in the deep vine shadows,
where feature matching finds few points. This step puts a seed point on each lattice point
that is far from every seed, has seed points on all sides, and that many training cameras see.
Each new point takes a low percentile of the nearby seed heights, so it lies on the ground and
not on the canopy, and the median colour of the low nearby seeds. The new points have no
track, so the native geometry audit, the reprojection scores and the loss masks do not change.

Run the step after the camera registration screen, because the screen needs a track of at
least two views for each point of ``points3D.txt``. The default policy is the one that closed
the flight-path holes of the P July 24 drone cohort on December 17.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
import hashlib
import json
import math
import os
from pathlib import Path
import struct
from typing import Any

from ingestion.workflows.splat_geometry import cameras, name_bytes, read, rotation

QUADRANTS = ((1, 1), (-1, 1), (-1, -1), (1, -1))
HELD_OUT_PREFIX = "eval_"
DEFAULT_SEED_FILL_POLICY: dict[str, float] = {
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

Point = tuple[tuple[Any, ...], bytes]
View = tuple[Sequence[float], Sequence[float], Sequence[float]]


def _percentile(values: Iterable[float], fraction: float) -> float:
    """Return the nearest-rank value at FRACTION of the sorted VALUES."""
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * fraction)]


def _similarity(matrix: Sequence[Sequence[float]]) -> float:
    """Return the squared scale and check that MATRIX is a positive uniform similarity."""
    columns = [[matrix[i][j] for i in range(3)] for j in range(3)]
    scale2 = sum(v * v for v in columns[0])
    if scale2 <= 0 or list(matrix[3]) != [0, 0, 0, 1]:
        raise ValueError("Seed fill needs a positive uniform similarity")
    for i, u in enumerate(columns):
        for j, v in enumerate(columns):
            dot = sum(a * b for a, b in zip(u, v))
            if not math.isclose(
                dot, scale2 if i == j else 0, rel_tol=1e-7, abs_tol=scale2 * 1e-7
            ):
                raise ValueError("Seed fill needs a positive uniform similarity")
    return scale2


def _read_points(path: Path) -> list[Point]:
    """Return each point row of a COLMAP points3D.bin with its raw track bytes."""
    points = []
    with path.open("rb") as stream:
        for _ in range(read(stream, "Q")[0]):
            row = read(stream, "QdddBBBdQ")
            raw = stream.read(row[-1] * 8)
            if len(raw) != row[-1] * 8:
                raise ValueError("Truncated point track")
            points.append((row, raw))
        if stream.read(1):
            raise ValueError("Trailing bytes after the point model")
    return points


def _training_views(model: Path, splits: Mapping[str, str]) -> list[View]:
    """Return the rotation, translation and pinhole terms of each training image."""
    calib = cameras(model)
    views = []
    with (model / "images.bin").open("rb") as stream:
        for _ in range(read(stream, "Q")[0]):
            row = read(stream, "IdddddddI")
            name = name_bytes(stream).decode()
            stream.seek(read(stream, "Q")[0] * 24, 1)
            if splits.get(name) == "train":
                views.append((rotation(row[1:5]), row[5:8], calib[row[8]][:6]))
    return views


def _seen_by(point: Sequence[float], views: Sequence[View], margin: float) -> int:
    """Return how many VIEWS project POINT at least MARGIN pixels inside the image."""
    count = 0
    x, y, z = point
    for r, t, (width, height, fx, fy, cx, cy) in views:
        pz = r[6] * x + r[7] * y + r[8] * z + t[2]
        if pz <= 0:
            continue
        u = fx * (r[0] * x + r[1] * y + r[2] * z + t[0]) / pz + cx
        v = fy * (r[3] * x + r[4] * y + r[5] * z + t[1]) / pz + cy
        if margin <= u <= width - margin and margin <= v <= height - margin:
            count += 1
    return count


def splits_from_names(names: Iterable[str]) -> dict[str, str]:
    """Return "eval" for each name whose file name starts with eval_, and "train" otherwise.

    Nerfstudio's filename evaluation mode holds out the images with "eval" in their names, and
    the i360 projection and the drone tiles name held-out views ``eval_...``.
    """
    return {
        name: "eval" if Path(name).name.startswith(HELD_OUT_PREFIX) else "train"
        for name in names
    }


def model_image_names(model: Path) -> list[str]:
    """Return the image names of MODEL/images.bin in file order."""
    names = []
    with (Path(model) / "images.bin").open("rb") as stream:
        for _ in range(read(stream, "Q")[0]):
            read(stream, "IdddddddI")
            names.append(name_bytes(stream).decode())
            stream.seek(read(stream, "Q")[0] * 24, 1)
    return names


def fill_seed_holes(
    model: Path,
    *,
    source_to_world: Sequence[Sequence[float]],
    context_bounds: Sequence[float],
    image_splits: Mapping[str, str],
    lattice_m: float = 0.25,
    minimum_gap_m: float = 0.45,
    radius_m: float = 2.0,
    minimum_neighbours: int = 8,
    minimum_camera_views: int = 6,
    image_margin_px: float = 16,
    ground_percentile: float = 0.1,
    colour_percentile: float = 0.25,
    maximum_fill_fraction: float = 0.25,
) -> dict[str, Any]:
    """Append ground seed points to the seed gaps of MODEL/points3D.bin in place.

    The step tests the points of a square lattice with lattice_m spacing in world metres,
    inside context_bounds (x0, y0, x1, y1). A lattice point gets a seed when its horizontal
    distance to the nearest seed is more than minimum_gap_m, when it has seed points in all
    four quadrants within radius_m and at least minimum_neighbours seed points in that
    radius, and when at least minimum_camera_views training cameras see it. It also appends
    the new points to MODEL/points3D.txt when that file exists. It returns the report and
    raises, with the model unchanged, when the new points exceed maximum_fill_fraction of the
    existing seed points.
    """
    model = Path(model)
    if not (
        lattice_m > 0
        and minimum_gap_m > 0
        and radius_m > minimum_gap_m
        and minimum_neighbours >= 1
        and minimum_camera_views >= 1
        and 0 <= ground_percentile <= colour_percentile <= 1
        and 0 < maximum_fill_fraction <= 1
        and image_margin_px >= 0
        and len(context_bounds) == 4
        and context_bounds[0] < context_bounds[2]
        and context_bounds[1] < context_bounds[3]
    ):
        raise ValueError("Invalid seed fill policy")
    matrix = source_to_world
    scale2 = _similarity(matrix)
    points = _read_points(model / "points3D.bin")
    if not points:
        raise ValueError("Seed fill needs seed points")
    # A grid of minimum_gap_m cells finds the seeds near a lattice point quickly.
    cell = minimum_gap_m
    world = []
    grid: dict[tuple[int, int], list[int]] = {}
    for index, (row, _) in enumerate(points):
        xyz = row[1:4]
        w = [sum(matrix[i][j] * xyz[j] for j in range(3)) + matrix[i][3] for i in range(3)]
        world.append(w)
        key = (math.floor(w[0] / cell), math.floor(w[1] / cell))
        grid.setdefault(key, []).append(index)
    views = _training_views(model, image_splits)

    def to_model(w: Sequence[float]) -> list[float]:
        # The inverse of the similarity M = sR is M^T / s^2: x = M^T (w - t) / s^2.
        d = [w[n] - matrix[n][3] for n in range(3)]
        return [sum(matrix[n][m] * d[n] for n in range(3)) / scale2 for m in range(3)]

    def near(x: float, y: float, radius: float) -> list[int]:
        i, j, reach = math.floor(x / cell), math.floor(y / cell), math.ceil(radius / cell)
        return [
            k
            for a in range(i - reach, i + reach + 1)
            for b in range(j - reach, j + reach + 1)
            for k in grid.get((a, b), ())
            if math.hypot(world[k][0] - x, world[k][1] - y) <= radius
        ]

    x0, y0, x1, y1 = context_bounds
    rejected = {"near_seed": 0, "open_side": 0, "few_neighbours": 0, "few_cameras": 0}
    fills: list[dict[str, Any]] = []
    for i in range(math.floor(x0 / lattice_m), math.ceil(x1 / lattice_m)):
        for j in range(math.floor(y0 / lattice_m), math.ceil(y1 / lattice_m)):
            x, y = (i + 0.5) * lattice_m, (j + 0.5) * lattice_m
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            if near(x, y, minimum_gap_m):
                rejected["near_seed"] += 1
                continue
            around = near(x, y, radius_m)
            sides = {(world[k][0] >= x, world[k][1] >= y) for k in around}
            if len(sides) < len(QUADRANTS):
                rejected["open_side"] += 1
                continue
            if len(around) < minimum_neighbours:
                rejected["few_neighbours"] += 1
                continue
            heights = [world[k][2] for k in around]
            ground = _percentile(heights, ground_percentile)
            limit = _percentile(heights, colour_percentile)
            low = [points[k][0][4:7] for k in around if world[k][2] <= limit]
            colour = [int(_percentile([c[n] for c in low], 0.5)) for n in range(3)]
            position = to_model((x, y, ground))
            seen = _seen_by(position, views, image_margin_px)
            if seen < minimum_camera_views:
                rejected["few_cameras"] += 1
                continue
            fills.append(
                {
                    "world_m": [round(x, 3), round(y, 3), round(ground, 3)],
                    "colour": colour,
                    "neighbours": len(around),
                    "cameras": seen,
                    "model": position,
                }
            )
    if len(fills) > maximum_fill_fraction * len(points):
        raise ValueError(f"Seed fill would add {len(fills)} points to {len(points)} seeds")
    before = hashlib.sha256((model / "points3D.bin").read_bytes()).hexdigest()
    next_id = max(row[0] for row, _ in points) + 1
    temporary = model / ".points3D.bin.fill"
    with temporary.open("wb") as stream:
        stream.write(struct.pack("<Q", len(points) + len(fills)))
        for row, raw in points:
            stream.write(struct.pack("<QdddBBBdQ", *row) + raw)
        for offset, fill in enumerate(fills):
            stream.write(
                struct.pack(
                    "<QdddBBBdQ", next_id + offset, *fill["model"], *fill["colour"], 0.0, 0
                )
            )
    os.replace(temporary, model / "points3D.bin")
    after = hashlib.sha256((model / "points3D.bin").read_bytes()).hexdigest()
    if (model / "points3D.txt").is_file():
        _append_text_points(model / "points3D.txt", fills, next_id)
    return {
        "status": "seed_gaps_filled",
        "policy": {
            "lattice_m": lattice_m,
            "minimum_gap_m": minimum_gap_m,
            "radius_m": radius_m,
            "minimum_neighbours": minimum_neighbours,
            "minimum_camera_views": minimum_camera_views,
            "image_margin_px": image_margin_px,
            "ground_percentile": ground_percentile,
            "colour_percentile": colour_percentile,
            "maximum_fill_fraction": maximum_fill_fraction,
        },
        "seed_points": len(points),
        "added_points": len(fills),
        "first_added_point_id": next_id,
        "added_area_m2": len(fills) * lattice_m * lattice_m,
        "rejected_lattice_points": rejected,
        "training_views": len(views),
        "points3D_sha256_before": before,
        "points3D_sha256_after": after,
        "added": [{k: v for k, v in fill.items() if k != "model"} for fill in fills],
    }


def _append_text_points(path: Path, fills: Sequence[Mapping[str, Any]], first_id: int) -> None:
    """Append the new points to a COLMAP points3D.txt and update its point count comment."""
    lines = path.read_text().splitlines(keepends=True)
    count = observations = 0
    for line in lines:
        if line.strip() and not line.startswith("#"):
            count += 1
            observations += (len(line.split()) - 8) // 2
    count += len(fills)
    mean = observations / count if count else 0
    header = f"# Number of points: {count}, mean track length: {mean!r}\n"
    marks = [i for i, line in enumerate(lines) if line.startswith("# Number of points:")]
    if len(marks) != 1:
        raise ValueError("points3D.txt needs one point count comment")
    lines[marks[0]] = header
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    for offset, fill in enumerate(fills):
        values = [first_id + offset, *fill["model"], *fill["colour"], 0.0]
        lines.append(" ".join(repr(v) for v in values) + "\n")
    temporary = path.with_name("." + path.name + ".fill")
    temporary.write_text("".join(lines))
    os.replace(temporary, path)


def main(argv: Sequence[str] | None = None) -> int:
    """Fill the seed gaps of one COLMAP model and write the report."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("model", type=Path, help="COLMAP model folder with points3D.bin")
    parser.add_argument(
        "--geometry",
        type=Path,
        required=True,
        help="JSON object with source_to_world (4 by 4) and context_bounds (x0, y0, x1, y1)",
    )
    parser.add_argument("--policy", type=Path, help="JSON object of seed fill rules to change")
    parser.add_argument("--output", type=Path, required=True, help="Report JSON to write")
    args = parser.parse_args(argv)
    geometry = json.loads(args.geometry.read_text())
    changes = json.loads(args.policy.read_text()) if args.policy else {}
    unknown = sorted(set(changes) - set(DEFAULT_SEED_FILL_POLICY))
    if unknown:
        raise ValueError(f"Unknown seed fill policy keys: {', '.join(unknown)}")
    report = fill_seed_holes(
        args.model,
        source_to_world=geometry["source_to_world"],
        context_bounds=geometry["context_bounds"],
        image_splits=splits_from_names(model_image_names(args.model)),
        **{**DEFAULT_SEED_FILL_POLICY, **changes},
    )
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
