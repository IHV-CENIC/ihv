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
):
    """Select co-visible, spatially diverse source views and retain explicit coverage holds."""
    import numpy as np
    from pathlib import Path
    from ingestion.workflows.splat_colmap_inputs import image_poses, point_tracks

    poses = image_poses(Path(model))
    ids = sorted(poses)
    indices = {ident: i for i, ident in enumerate(ids)}
    inventory = {f["image"]: f for f in frames}
    matrix = np.asarray(source_to_world)
    boxes = np.asarray([t["context_bounds"] for t in grid["tiles"]])
    scores = np.zeros((len(boxes), len(ids)), dtype=np.int32)
    support = np.zeros(len(boxes), dtype=np.int64)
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
    positions = np.asarray([poses[i]["center"] for i in ids])
    positions = positions @ matrix[:3, :3].T + matrix[:3, 3]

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
        for split, budget in [("train", train_views), ("eval", eval_views)]:
            candidates = [
                i
                for i, ident in enumerate(ids)
                if inventory[poses[ident]["image"]].get(
                    "split",
                    "eval"
                    if Path(poses[ident]["image"]).name.startswith("eval_")
                    else "train",
                )
                == split
            ]
            threshold = max(
                50, max((int(scores[tile_index, i]) for i in candidates), default=0) * 0.12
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
                chosen.extend(diverse(members, budget // max(1, len(groups))))
            if len(chosen) < min(budget, len(pool)):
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
