"""Compose owned tile cores through the pinned upstream Gaussian transform implementation."""

from __future__ import annotations
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path
import numpy as np
from ingestion.workflows.splat_ply import audit_gaussian_ply


def canonical_similarity(value) -> tuple[np.ndarray, float, float]:
    """Normalize bounded native float32 roundoff and reject material shear or reflection."""
    matrix = np.asarray(value, dtype="f8")
    if (
        matrix.shape != (4, 4)
        or not np.isfinite(matrix).all()
        or not np.array_equal(matrix[3], [0, 0, 0, 1])
    ):
        raise ValueError("Invalid similarity matrix")
    linear = matrix[:3, :3]
    u, singular, vt = np.linalg.svd(linear)
    scale = (
        float(singular[0]) * float(np.mean(singular / singular[0])) if singular[0] > 0 else 0.0
    )
    rotation = u @ vt
    if scale <= 0 or not math.isfinite(scale) or np.linalg.det(rotation) < 0:
        raise ValueError("Transform must be a positive uniform similarity")
    correction = float(np.max(np.abs(linear / scale - rotation)))
    if not math.isfinite(correction) or correction > 1e-6:
        raise ValueError("Transform must be a positive uniform similarity")
    matrix = matrix.copy()
    matrix[:3, :3] = scale * rotation
    return matrix, scale, correction


def _xy_bounds(value) -> np.ndarray:
    bounds = np.asarray(value, dtype="f8")
    if (
        bounds.shape != (4,)
        or not np.isfinite(bounds).all()
        or bounds[0] >= bounds[2]
        or bounds[1] >= bounds[3]
    ):
        raise ValueError("Invalid XY ownership bounds")
    return bounds


def _size_cap(value) -> float | None:
    """Return the optional cap on each Gaussian's widest standard deviation, in metres."""
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError("The size cap must be a positive finite number of metres")
    return float(value)


def compose_gaussian_tiles(
    manifest_path: Path, output_path: Path, *, timeout: int = 1800
) -> dict:
    """Validate known similarities and publish one verified SH3 PLY without changing inputs.

    An optional ``maximum_standard_deviation`` drops each owned Gaussian whose widest axis is
    larger, in world metres. Each tile row then counts the dropped Gaussians as ``oversized``.
    """
    manifest = json.loads(Path(manifest_path).read_text())
    output = Path(output_path).resolve()
    if output.exists():
        raise FileExistsError(output)
    cap = _size_cap(manifest.get("maximum_standard_deviation"))
    tiles = manifest.get("tiles", [])
    if not tiles or len({v["id"] for v in tiles}) != len(tiles):
        raise ValueError("Unique tile inputs are required")
    sources = []
    rectangles = []
    roundoff = []
    for tile in tiles:
        source = Path(tile["ply"]).resolve()
        if source == output:
            raise ValueError("Source and output must differ")
        matrix, scale, correction = canonical_similarity(tile["transform"])
        bounds = _xy_bounds(tile["bounds"])
        tile["transform"] = matrix.tolist()
        roundoff.append({"id": tile["id"], "maximum_relative_correction": correction})
        tile["ply"] = str(source)
        tile["scale"] = scale
        sources.append(audit_gaussian_ply(source))
        rectangles.append(bounds)
    regions = manifest.get("uncovered_regions", [])
    identities = {tile["id"] for tile in tiles}
    for region in regions:
        if (
            not isinstance(region.get("id"), str)
            or not region["id"]
            or region["id"] in identities
            or not isinstance(region.get("reason"), str)
            or not region["reason"]
        ):
            raise ValueError("Coverage ownership holds require unique ids and reasons")
        identities.add(region["id"])
        rectangles.append(_xy_bounds(region["bounds"]))
    covered_area = sum(float((b[2] - b[0]) * (b[3] - b[1])) for b in rectangles[: len(tiles)])
    uncovered_area = sum(
        float((b[2] - b[0]) * (b[3] - b[1])) for b in rectangles[len(tiles) :]
    )
    domain = np.asarray(
        manifest.get(
            "bounds",
            [
                min(b[0] for b in rectangles),
                min(b[1] for b in rectangles),
                max(b[2] for b in rectangles),
                max(b[3] for b in rectangles),
            ],
        ),
        dtype="f8",
    )
    if (
        domain.shape != (4,)
        or not np.isfinite(domain).all()
        or domain[0] >= domain[2]
        or domain[1] >= domain[3]
    ):
        raise ValueError("Invalid output ownership domain")
    active: list[np.ndarray] = []
    area = 0.0
    for index in sorted(range(len(rectangles)), key=lambda i: rectangles[i][0]):
        b = rectangles[index]
        if b[0] < domain[0] or b[1] < domain[1] or b[2] > domain[2] or b[3] > domain[3]:
            raise ValueError("Tile ownership exceeds the output domain")
        if index < len(tiles):
            tile = tiles[index]
            if tile.get("last_x") is not bool(b[2] == domain[2]) or tile.get(
                "last_y"
            ) is not bool(b[3] == domain[3]):
                raise ValueError(
                    "Tile ownership maximum flags disagree with the output domain"
                )
        active = [a for a in active if a[2] > b[0]]
        if any(min(a[3], b[3]) > max(a[1], b[1]) for a in active):
            raise ValueError("Tile ownership rectangles overlap")
        active.append(b)
        area += (b[2] - b[0]) * (b[3] - b[1])
    if not math.isclose(
        area, (domain[2] - domain[0]) * (domain[3] - domain[1]), rel_tol=1e-12, abs_tol=1e-12
    ):
        raise ValueError("Tile ownership leaves gaps in the output domain")
    output.parent.mkdir(parents=True, exist_ok=True)
    scratch = tempfile.TemporaryDirectory(prefix=".splat-compose-", dir=output.parent)
    pending = Path(scratch.name) / "output.ply"
    request = Path(scratch.name) / "request.json"
    request.write_text(
        json.dumps({"tiles": tiles, "output": str(pending), "maximum_standard_deviation": cap})
    )
    owner = Path(__file__).resolve().parents[2] / "splat/tools/compose_splats.mjs"
    try:
        done = subprocess.run(
            ["node", str(owner), str(request)],
            capture_output=True,
            text=True,
            check=True,
            timeout=timeout,
        )
        result = json.loads(done.stdout.split("IHV_SPLAT_COMPOSE_RESULT ")[-1])
        proof = audit_gaussian_ply(pending)
        if proof["gaussians"] != result["gaussians"]:
            raise ValueError("Compositor row count mismatch")
        if any(audit_gaussian_ply(Path(p["path"]))["sha256"] != p["sha256"] for p in sources):
            raise ValueError("Composition modified a source")
        # Publish on the same filesystem without replacing a concurrent winner.
        os.link(pending, output)
        return {
            **proof,
            "path": str(output),
            "sources": sources,
            "tool": "@playcanvas/splat-transform@3.11.1",
            "ownership": "half-open XY cores; no height filter"
            + ("" if cap is None else f"; widest axis at most {cap:g} m"),
            **({} if cap is None else {"maximum_standard_deviation": cap}),
            "similarity_roundoff": roundoff,
            "coverage": {
                "bounds": domain.tolist(),
                "covered_xy_area": covered_area,
                "uncovered_xy_area": uncovered_area,
                "coordinate_units": manifest.get("coordinate_units", "unspecified"),
                "uncovered_regions": regions,
            },
            **result,
        }
    finally:
        scratch.cleanup()
