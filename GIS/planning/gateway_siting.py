"""Screen gateway sites against projected terrain and weighted sensor locations."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from matplotlib.path import Path as Polygon


@dataclass
class TerrainStudy:
    """Own terrain interpolation, sensor weights, and line-of-sight screening."""

    terrain: NDArray[np.float32]
    transform: list[float]
    polygons: list[tuple[str, NDArray[np.float64]]]
    names: list[str]
    targets: NDArray[np.float64]
    weights: NDArray[np.float64]
    interpolation: str = "bilinear"
    sensor_height: float = 1.2

    def __post_init__(self) -> None:
        """Reject misaligned sensor arrays and unsupported terrain before screening."""
        if self.targets.shape != (len(self.names), 2) or self.weights.shape != (
            len(self.names),
        ):
            raise ValueError(
                "Sensor names, coordinates, and weights must have matching lengths"
            )
        if (
            not len(self.names)
            or not np.isfinite(self.weights).all()
            or (self.weights <= 0).any()
        ):
            raise ValueError("Sensor weights must be finite and positive")
        if self.terrain.ndim != 2 or min(self.terrain.shape) < 2:
            raise ValueError("Terrain must have at least 2 by 2 cells")
        if len(self.transform) != 6 or not np.isfinite(self.transform).all():
            raise ValueError("Terrain requires six finite transform values")
        if (
            self.transform[2]
            or self.transform[4]
            or self.transform[1] <= 0
            or self.transform[5] >= 0
        ):
            raise ValueError("Terrain must be an unrotated east-positive, north-negative grid")
        if not np.isfinite(self.terrain).all():
            raise ValueError("Terrain contains nonfinite elevations")
        if self.interpolation not in {"nearest", "bilinear"}:
            raise ValueError("Interpolation must be nearest or bilinear")
        if not np.isfinite(self.sensor_height) or self.sensor_height < 0:
            raise ValueError("Sensor height must be finite and nonnegative")
        self.validate_points(self.targets)

    def validate_points(self, points: NDArray[np.float64]) -> None:
        """Require finite coordinate pairs within the raster footprint."""
        if points.ndim == 0 or points.shape[-1] != 2 or not np.isfinite(points).all():
            raise ValueError("Coordinates must be finite two-element pairs")
        height, width = self.terrain.shape
        x, dx, _, y, _, dy = self.transform
        if (
            (points[..., 0] < x).any()
            or (points[..., 0] > x + width * dx).any()
            or (points[..., 1] > y).any()
            or (points[..., 1] < y + height * dy).any()
        ):
            raise ValueError("Coordinates fall outside the terrain raster")

    @classmethod
    def load(
        cls, data: Path, weights: dict[str, float], interpolation: str, sensor_height: float
    ) -> TerrainStudy:
        """Read co-projected raster and GeoJSON inputs from one data directory."""
        info = json.loads((data / "terrain-info.json").read_text())
        width, height = info["size"]
        transform = info["geoTransform"]
        if width < 2 or height < 2 or transform[2] or transform[4]:
            raise ValueError("Terrain must be an unrotated grid with at least 2 by 2 cells")
        if transform[1] <= 0 or transform[5] >= 0:
            raise ValueError("Terrain must have positive east and negative north pixel steps")
        terrain = np.fromfile(data / "terrain.bin", dtype="<f4").reshape(height, width)
        for band in info.get("bands", []):
            if "noDataValue" in band and (terrain == band["noDataValue"]).any():
                raise ValueError("Terrain contains NoData cells")
        features = json.loads((data / "sensors-utm.geojson").read_text())["features"]
        locations = {
            f["properties"]["sensor_name"]: f["geometry"]["coordinates"][:2] for f in features
        }
        if not weights or any(not np.isfinite(v) or v <= 0 for v in weights.values()):
            raise ValueError("Sensor weights must be finite and positive")
        polygons: list[tuple[str, NDArray[np.float64]]] = []
        blocks = json.loads((data / "blocks-utm.geojson").read_text())["features"]
        for feature in blocks:
            geometry = feature["geometry"]
            if geometry["type"] not in {"Polygon", "MultiPolygon"}:
                raise ValueError("Block geometry must be Polygon or MultiPolygon")
            coordinates = geometry["coordinates"]
            parts = [coordinates] if geometry["type"] == "Polygon" else coordinates
            if any(len(part) != 1 for part in parts):
                raise ValueError("Block polygon holes are not supported")
            rings = (
                [coordinates[0]]
                if geometry["type"] == "Polygon"
                else [p[0] for p in coordinates]
            )
            polygons.extend(
                (str(feature["properties"]["block_id"]), np.asarray(ring, dtype=float)[:, :2])
                for ring in rings
            )
        return cls(
            terrain,
            transform,
            polygons,
            list(weights),
            np.asarray([locations[name] for name in weights], dtype=float),
            np.asarray(list(weights.values()), dtype=float),
            interpolation,
            sensor_height,
        )

    def elevation(self, points: NDArray[np.float64]) -> NDArray[Any]:
        """Sample terrain using the selected historical interpolation method."""
        points = np.asarray(points)
        self.validate_points(points)
        height, width = self.terrain.shape
        origin_x, step_x, _, origin_y, _, step_y = self.transform
        if self.interpolation == "nearest":
            ix = np.clip(((points[..., 0] - origin_x) / step_x).astype(int), 0, width - 1)
            iy = np.clip(((points[..., 1] - origin_y) / step_y).astype(int), 0, height - 1)
            return self.terrain[iy, ix]
        x = np.clip((points[..., 0] - origin_x) / step_x - 0.5, 0, width - 1.001)
        y = np.clip((points[..., 1] - origin_y) / step_y - 0.5, 0, height - 1.001)
        ix, iy = x.astype(int), y.astype(int)
        dx, dy = x - ix, y - iy
        return (
            self.terrain[iy, ix] * (1 - dx) * (1 - dy)
            + self.terrain[iy, ix + 1] * dx * (1 - dy)
            + self.terrain[iy + 1, ix] * (1 - dx) * dy
            + self.terrain[iy + 1, ix + 1] * dx * dy
        )

    def assess(self, candidates: NDArray[np.float64], mast: float) -> tuple[NDArray[Any], ...]:
        """Return weighted scores, visibility, clearance, and distance in bounded batches."""
        if candidates.ndim != 2:
            raise ValueError("Candidates must be an array of coordinate pairs")
        self.validate_points(candidates)
        target_elevations = self.elevation(self.targets) + self.sensor_height
        fractions = np.linspace(0.01, 0.99, 160)
        batches: list[list[NDArray[Any]]] = [[], [], [], []]
        for start in range(0, len(candidates), 256):
            sites = candidates[start : start + 256]
            points = (
                sites[:, None, None, :] * (1 - fractions[None, None, :, None])
                + self.targets[None, :, None, :] * fractions[None, None, :, None]
            )
            line = (self.elevation(sites) + mast)[:, None, None] * (
                1 - fractions
            ) + target_elevations[None, :, None] * fractions
            minimum = (line - self.elevation(points)).min(axis=-1)
            distance = np.linalg.norm(sites[:, None, :] - self.targets[None, :, :], axis=-1)
            obstruction = np.maximum(0, -minimum)
            score = (
                (np.log10(np.maximum(distance, 10)) * 20 + obstruction * 3)
                @ self.weights
                / self.weights.sum()
            )
            visible = (minimum >= 0) @ self.weights / self.weights.sum()
            for output, values in zip(batches, (score, visible, minimum, distance)):
                output.append(values)
        if not len(candidates):
            raise ValueError("No candidate sites match the search settings")
        return tuple(np.concatenate(batch) for batch in batches)

    def candidates(
        self, bounds: list[float], spacing: float, mode: str, edge_range: list[float]
    ) -> NDArray[np.float64]:
        """Select grid sites inside blocks or within an exterior perimeter band."""
        xx, yy = np.meshgrid(
            np.arange(bounds[0], bounds[2] + spacing * 0.1, spacing),
            np.arange(bounds[1], bounds[3] + spacing * 0.1, spacing),
        )
        grid = np.c_[xx.ravel(), yy.ravel()]
        inside = np.zeros(len(grid), dtype=bool)
        edge = np.full(len(grid), np.inf)
        for _, polygon in self.polygons:
            inside |= Polygon(polygon).contains_points(grid)
            if mode == "perimeter":
                for a, b in zip(polygon[:-1], polygon[1:]):
                    ab = b - a
                    fraction = np.clip(((grid - a) @ ab) / max(ab @ ab, 1e-12), 0, 1)
                    edge = np.minimum(
                        edge, np.linalg.norm(grid - (a + fraction[:, None] * ab), axis=1)
                    )
        selected = (
            inside
            if mode == "interior"
            else (~inside & (edge >= edge_range[0]) & (edge <= edge_range[1]))
        )
        return grid[selected]


def rank_sites(
    study: TerrainStudy,
    candidates: NDArray[np.float64],
    heights: list[float],
    separation: float,
    count: int,
    center: NDArray[np.float64] | None,
) -> list[dict[str, Any]]:
    """Rank by visibility, then score, with an optional distance tie-breaker."""
    results = []
    for mast in heights:
        score, visible, clearances, distances = study.assess(candidates, mast)
        keys = (
            (score, -visible)
            if center is None
            else (np.linalg.norm(candidates - center, axis=1), score, -visible)
        )
        selected: list[NDArray[np.float64]] = []
        for index in np.lexsort(keys):
            point = candidates[index]
            if all(np.linalg.norm(point - previous) > separation for previous in selected):
                selected.append(point)
                results.append(
                    {
                        "mast": mast,
                        "xy": point.tolist(),
                        "elevation": float(study.elevation(point)),
                        "visible_weight": float(visible[index]),
                        "score": float(score[index]),
                        "clearances": clearances[index].tolist(),
                        "distances": distances[index].tolist(),
                        "block": next(
                            (
                                name
                                for name, p in study.polygons
                                if Polygon(p).contains_point(point)
                            ),
                            None,
                        ),
                    }
                )
            if len(selected) == count:
                break
    return results


def plot_sites(study: TerrainStudy, results: list[dict[str, Any]], output: Path) -> None:
    """Draw the terrain, sensor locations, and selected sites without historical labels."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    height, width = study.terrain.shape
    x, dx, _, y, _, dy = study.transform
    fig, ax = plt.subplots(figsize=(11, 9))
    raster = ax.imshow(
        study.terrain, extent=(x, x + width * dx, y + height * dy, y), cmap="terrain"
    )
    for name, polygon in study.polygons:
        ax.plot(polygon[:, 0], polygon[:, 1], color="white", linewidth=0.8)
        ax.annotate(name, tuple(polygon.mean(axis=0)), fontsize=8)
    for name, point in zip(study.names, study.targets):
        ax.scatter(point[0], point[1], color="crimson", s=25)
        ax.annotate(name, (point[0], point[1]), fontsize=7)
    for row in results:
        ax.scatter(
            row["xy"][0], row["xy"][1], marker="*", s=100, color="cyan", edgecolors="black"
        )
    ax.set_aspect("equal")
    ax.set_xlabel("Projected easting (m)")
    ax.set_ylabel("Projected northing (m)")
    ax.set_title("Gateway terrain screening")
    fig.colorbar(raster, ax=ax, label="Terrain elevation (m)")
    fig.tight_layout()
    fig.savefig(output, dpi=160)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    """Screen explicit inputs without relying on incident dates or source snippets."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument(
        "--weights", type=Path, required=True, help="JSON object: sensor name to weight"
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--mode", choices=("interior", "perimeter", "sites"), default="interior"
    )
    parser.add_argument(
        "--sites", type=Path, help="JSON object: site name to projected [x, y]"
    )
    parser.add_argument(
        "--bounds", nargs=4, type=float, metavar=("XMIN", "YMIN", "XMAX", "YMAX")
    )
    parser.add_argument("--center", nargs=2, type=float)
    parser.add_argument("--spacing", type=float, default=10)
    parser.add_argument("--padding", type=float, default=100)
    parser.add_argument("--edge-range", nargs=2, type=float, default=[3, 60])
    parser.add_argument("--heights", nargs="+", type=float, default=[3, 6, 10])
    parser.add_argument("--sensor-height", type=float, default=1.2)
    parser.add_argument("--separation", type=float, default=100)
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--interpolation", choices=("nearest", "bilinear"), default="bilinear")
    args = parser.parse_args(argv)
    values = [
        args.spacing,
        args.padding,
        args.sensor_height,
        args.separation,
        *args.heights,
        *args.edge_range,
    ]
    if (
        not all(np.isfinite(value) and value >= 0 for value in values)
        or args.spacing == 0
        or args.count <= 0
    ):
        parser.error(
            "Distances and heights must be finite and nonnegative; "
            "spacing and count must be positive"
        )
    if args.edge_range[0] > args.edge_range[1]:
        parser.error("Edge distances must be in increasing order")
    if args.mode == "sites" and args.sites is None:
        parser.error("--sites is required in sites mode")
    if args.center is not None and not np.isfinite(args.center).all():
        parser.error("Center coordinates must be finite")
    study = TerrainStudy.load(
        args.data_dir,
        json.loads(args.weights.read_text()),
        args.interpolation,
        args.sensor_height,
    )
    if args.mode == "sites":
        sites = json.loads(args.sites.read_text())
        if not isinstance(sites, dict) or not sites:
            parser.error("Sites must be a nonempty JSON object of coordinate pairs")
        results: list[dict[str, Any]] = []
        for name, coordinates in sites.items():
            point = np.asarray(coordinates, dtype=float)
            if point.shape != (2,):
                parser.error("Each named site must contain exactly two coordinates")
            study.validate_points(point)
            rows = rank_sites(study, point[None, :], args.heights, 0, 1, None)
            results.extend({**row, "site": name} for row in rows)
    else:
        bounds = args.bounds or [
            *list(study.targets.min(axis=0) - args.padding),
            *list(study.targets.max(axis=0) + args.padding),
        ]
        if not all(np.isfinite(bounds)) or bounds[0] > bounds[2] or bounds[1] > bounds[3]:
            parser.error("Search bounds must be finite and ordered")
        candidates = study.candidates(bounds, args.spacing, args.mode, args.edge_range)
        center = np.asarray(args.center) if args.center else None
        results = rank_sites(
            study, candidates, args.heights, args.separation, args.count, center
        )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "ranking.json").write_text(
        json.dumps({"sensors": study.names, "results": results}, indent=2, allow_nan=False)
        + "\n"
    )
    plot_sites(study, results, args.output_dir / "sites.png")
    print(f"Saved {len(results)} site assessments to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
