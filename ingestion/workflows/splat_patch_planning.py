"""Plan shared-frame training contexts and disjoint output cores for complete captures."""

from __future__ import annotations
import math
from collections.abc import Sequence
from typing import Any


def revise_patch_views(
    image_names,
    unsupported_image,
    replacement_images,
    *,
    rejected_images,
    eligible_images,
    allow_reduction=False,
    minimum_train_views=32,
    minimum_eval_views=4,
):
    """Replace an unsupported view or remove an extra view within explicit cohort floors."""
    from pathlib import Path

    def split(name):
        return "eval" if Path(name).name.startswith("eval_") else "train"

    if any(
        isinstance(v, bool) or not isinstance(v, int) or v < 1
        for v in [minimum_train_views, minimum_eval_views]
    ):
        raise ValueError("Positive integer cohort floors are required")
    names = set(image_names)
    if len(names) != len(image_names) or unsupported_image not in names:
        raise ValueError("A unique selected unsupported image is required")
    category = split(unsupported_image)
    groups = [key for key, values in replacement_images.items() if unsupported_image in values]
    if len(groups) != 1 or not groups[0].endswith("_" + category):
        raise ValueError("Unsupported image must belong to one declared split bank")
    group = groups[0]
    bank = [
        *replacement_images[group],
        *[
            name
            for key, values in replacement_images.items()
            if key != group and key.endswith("_" + category)
            for name in values
        ],
    ]
    replacement = next(
        (
            name
            for name in bank
            if name not in names
            and name not in rejected_images
            and name in eligible_images
            and split(name) == category
        ),
        None,
    )
    counts = {
        value: sum(split(name) == value for name in names) for value in ["train", "eval"]
    }
    floor = minimum_train_views if category == "train" else minimum_eval_views
    if replacement is None and (not allow_reduction or counts[category] <= floor):
        raise ValueError("No supported replacement remains for " + unsupported_image)
    names.remove(unsupported_image)
    if replacement is not None:
        names.add(replacement)
    return {
        "image_names": sorted(names),
        "removed": unsupported_image,
        "replacement": replacement,
        "action": "replace" if replacement is not None else "remove_unsupported",
        "counts": {
            value: sum(split(name) == value for name in names) for value in ["train", "eval"]
        },
    }


def build_patch_grid(
    bounds: Sequence[float], *, training_extent: Sequence[float], overlap: float = 0.5
) -> dict[str, Any]:
    """Cover the XY domain exactly once with overlapping training context."""
    if (
        len(bounds) != 4
        or len(training_extent) != 2
        or not all(math.isfinite(float(v)) for v in [*bounds, *training_extent, overlap])
    ):
        raise ValueError("Finite XY bounds, extent and overlap are required")
    x0, y0, x1, y1 = map(float, bounds)
    width, height = map(float, training_extent)
    if width <= 0 or height <= 0 or x1 <= x0 or y1 <= y0 or not 0 <= overlap < 1:
        raise ValueError("Positive extents and overlap below one are required")
    dx, dy = width * (1 - overlap), height * (1 - overlap)

    def cells(span, step):
        ratio = span / step
        nearest = round(ratio)
        return max(
            1, nearest if math.isclose(ratio, nearest, rel_tol=1e-12) else math.ceil(ratio)
        )

    nx = cells(x1 - x0, dx)
    ny = cells(y1 - y0, dy)
    if nx * ny > 10000:
        raise ValueError("Patch count exceeds the explicit planning limit")
    tiles = []
    for iy in range(ny):
        for ix in range(nx):
            left, bottom = x0 + ix * dx, y0 + iy * dy
            right = x1 if ix == nx - 1 else x0 + (ix + 1) * dx
            top = y1 if iy == ny - 1 else y0 + (iy + 1) * dy
            cx, cy = (left + right) / 2, (bottom + top) / 2
            tiles.append(
                {
                    "id": f"x{ix:03d}-y{iy:03d}",
                    "bounds": [left, bottom, right, top],
                    "context_bounds": [
                        cx - width / 2,
                        cy - height / 2,
                        cx + width / 2,
                        cy + height / 2,
                    ],
                    "last_x": ix == nx - 1,
                    "last_y": iy == ny - 1,
                }
            )
    return {
        "bounds": list(bounds),
        "training_extent": list(training_extent),
        "overlap": overlap,
        "tiles": tiles,
        "ownership": "half-open XY cells, inclusive outer maximum",
        "height_filter": False,
    }


def select_patch_views(
    model,
    frames,
    grid,
    source_to_world,
    *,
    train_views=64,
    eval_views=4,
    minimum_train_views=32,
    minimum_point_training_views=3,
    coverage_cells_per_core=8,
    minimum_core_support_points=100,
):
    """Preserve spatial training-track support before selecting held-out evaluation views.

    Coverage estimates count distinct training observations, not native admission's
    ray-angle or feature-binding checks. Native input admission remains required.

    The compositor keeps only the Gaussians whose means fall in a tile's core. A tile whose
    selected training views support fewer than ``minimum_core_support_points`` core points
    gets the ``insufficient_core_support`` hold, even when its context is well supported.
    """
    import numpy as np
    from collections import Counter
    from pathlib import Path
    from ingestion.workflows.splat_colmap_inputs import image_poses, point_tracks

    if any(
        isinstance(value, bool) or not isinstance(value, int) or value < 1
        for value in [
            train_views,
            eval_views,
            minimum_train_views,
            minimum_point_training_views,
            coverage_cells_per_core,
            minimum_core_support_points,
        ]
    ):
        raise ValueError("Positive integer view budgets and coverage settings are required")
    poses = image_poses(Path(model))
    ids = sorted(poses)
    indices = {ident: i for i, ident in enumerate(ids)}
    inventory = {f["image"]: f for f in frames}
    matrix = np.asarray(source_to_world)
    boxes = np.asarray([t["context_bounds"] for t in grid["tiles"]])
    scores = np.zeros((len(boxes), len(ids)), dtype=np.int32)
    support = np.zeros(len(boxes), dtype=np.int64)
    # Cores are half-open, and only tiles on the outer maximum include that boundary.
    cores = np.asarray([t["bounds"] for t in grid["tiles"]])
    last_x = np.asarray([bool(t["last_x"]) for t in grid["tiles"]])
    last_y = np.asarray([bool(t["last_y"]) for t in grid["tiles"]])
    core_support = np.zeros(len(boxes), dtype=np.int64)
    core_tracks = [[] for _ in boxes]

    def view_split(index):
        name = poses[ids[index]]["image"]
        return inventory[name].get(
            "split", "eval" if Path(name).name.startswith("eval_") else "train"
        )

    training = {i for i in range(len(ids)) if view_split(i) == "train"}
    cell_extent = (
        np.asarray(grid["training_extent"]) * (1 - grid["overlap"]) / coverage_cells_per_core
    )
    reference_tracks = [[] for _ in boxes]
    for xyz, tracks in point_tracks(Path(model)):
        x, y, _ = matrix[:3, :3] @ xyz + matrix[:3, 3]
        hits = np.flatnonzero(
            (boxes[:, 0] <= x) & (x < boxes[:, 2]) & (boxes[:, 1] <= y) & (y < boxes[:, 3])
        )
        if len(hits):
            obs = sorted({indices[int(i)] for i in tracks if int(i) in indices})
            if len(obs) < 2:
                continue
            support[hits] += 1
            scores[np.ix_(hits, obs)] += 1
            owners = hits[
                (cores[hits, 0] <= x)
                & ((x < cores[hits, 2]) | (last_x[hits] & (x == cores[hits, 2])))
                & (cores[hits, 1] <= y)
                & ((y < cores[hits, 3]) | (last_y[hits] & (y == cores[hits, 3])))
            ]
            core_support[owners] += 1
            # A repeated image observation is not a distinct triangulation view.
            training_obs = tuple(i for i in obs if i in training)
            if len(obs) == len(tracks) and len(training_obs) >= minimum_point_training_views:
                cell = (math.floor(x / cell_extent[0]), math.floor(y / cell_extent[1]))
                row = (cell, training_obs)
                for hit in hits:
                    reference_tracks[hit].append(row)
                for owner in owners:
                    core_tracks[owner].append(training_obs)
    positions = np.asarray([poses[i]["center"] for i in ids])
    positions = positions @ matrix[:3, :3].T + matrix[:3, 3]

    def training_coverage(pool, budget, rows):
        pool_set = set(pool)
        rows = [(cell, tuple(i for i in obs if i in pool_set)) for cell, obs in rows]
        rows = [(cell, obs) for cell, obs in rows if len(obs) >= minimum_point_training_views]
        populations = Counter(cell for cell, _ in rows)
        weights = np.asarray([1 / populations[cell] for cell, _ in rows])
        point_indices = np.asarray(
            [point for point, (_, obs) in enumerate(rows) for _ in obs], dtype=np.int64
        )
        view_indices = np.asarray([i for _, obs in rows for i in obs], dtype=np.int64)
        observed = np.zeros(len(rows), dtype=np.int32)
        chosen = []
        remaining = list(pool)
        while remaining and len(chosen) < budget:
            missing = np.maximum(1, minimum_point_training_views - observed)
            gains = np.bincount(
                view_indices,
                weights=(weights * (observed < minimum_point_training_views) / missing)[
                    point_indices
                ],
                minlength=len(ids),
            )
            best = max(remaining, key=lambda i: (gains[i], scores[tile_index, i], -i))
            if gains[best] <= 0:
                chosen.extend(i for i in diverse(pool, budget) if i not in chosen)
                chosen = chosen[:budget]
                break
            chosen.append(best)
            remaining.remove(best)
            observed[point_indices[view_indices == best]] += 1
        # Include any spatial-diversity fill in the reported support estimate.
        observed = np.bincount(
            point_indices[np.isin(view_indices, chosen)], minlength=len(rows)
        )
        supported = observed >= minimum_point_training_views
        return chosen, {
            "reference_points": len(rows),
            "supported_points": int(supported.sum()),
            "supported_fraction": float(supported.mean()) if len(rows) else 0.0,
            "spatially_balanced_fraction": (
                float(weights[supported].sum() / weights.sum()) if len(rows) else 0.0
            ),
            "spatial_cells": len(populations),
            "minimum_training_observations": minimum_point_training_views,
            "native_admission_required": True,
        }

    def diverse(pool, budget):
        if not pool:
            return []
        chosen = [max(pool, key=lambda i: scores[tile_index, i])]
        while len(chosen) < min(budget, len(pool)):
            candidates = [i for i in pool if i not in chosen]
            chosen.append(
                max(
                    candidates,
                    key=lambda i: (
                        min(
                            np.linalg.norm(positions[i, :2] - positions[j, :2]) for j in chosen
                        )
                        * np.sqrt(
                            scores[tile_index, i] / max(scores[tile_index, p] for p in pool)
                        )
                    ),
                )
            )
        return chosen

    tiles = []
    for tile_index, tile in enumerate(grid["tiles"]):
        thresholds = {}
        selected = []
        counts = {}
        holds = []
        replacement_images = {}
        coverage = {}
        for split, budget in [("train", train_views), ("eval", eval_views)]:
            candidates = [i for i in range(len(ids)) if view_split(i) == split]
            threshold = (
                50
                if split == "train"
                else max(
                    50,
                    max((int(scores[tile_index, i]) for i in candidates), default=0) * 0.12,
                )
            )
            pool = [i for i in candidates if scores[tile_index, i] >= threshold]
            thresholds[split] = threshold
            groups = sorted(
                {inventory[poses[ids[i]]["image"]].get("view_group", "capture") for i in pool}
            )
            chosen = []
            for group in groups:
                members = [
                    i
                    for i in pool
                    if inventory[poses[ids[i]]["image"]].get("view_group", "capture") == group
                ]
                replacement_images[group + "_" + split] = [
                    poses[ids[i]]["image"]
                    for i in sorted(members, key=lambda i: -scores[tile_index, i])
                ]
                if split == "eval":
                    chosen.extend(diverse(members, budget // max(1, len(groups))))
            if split == "train":
                chosen, coverage = training_coverage(
                    pool, budget, reference_tracks[tile_index]
                )
                if coverage["supported_points"] < 100:
                    holds.append("insufficient_training_seed_support")
                selected_training = set(chosen[:budget])
                coverage["core_reference_points"] = len(core_tracks[tile_index])
                coverage["core_supported_points"] = sum(
                    len(selected_training.intersection(obs)) >= minimum_point_training_views
                    for obs in core_tracks[tile_index]
                )
                if coverage["core_supported_points"] < minimum_core_support_points:
                    holds.append("insufficient_core_support")
            elif len(chosen) < min(budget, len(pool)):
                chosen.extend(i for i in diverse(pool, budget) if i not in chosen)
            chosen = chosen[:budget]
            selected.extend(chosen)
            counts[split] = len(chosen)
            if len(chosen) < (minimum_train_views if split == "train" else eval_views):
                holds.append("insufficient_" + split + "_views")
        if support[tile_index] < 100:
            holds.append("insufficient_point_support")
        tiles.append(
            {
                **tile,
                "image_names": sorted(poses[ids[i]]["image"] for i in selected),
                "counts": counts,
                "support_points": int(support[tile_index]),
                "core_support_points": int(core_support[tile_index]),
                "estimated_training_coverage": coverage,
                "minimum_observations": thresholds,
                "holds": holds,
                "replacement_images": replacement_images,
            }
        )
    return {
        **grid,
        "tiles": tiles,
        "source_registered_views": len(ids),
        "source_frame_count": len(frames),
        "unregistered_images": sorted(set(inventory) - {p["image"] for p in poses.values()}),
        "source_to_world": source_to_world,
    }
