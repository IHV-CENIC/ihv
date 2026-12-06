"""Screen COLMAP camera coverage by source before Gaussian training.

This screen does not establish geometric accuracy or splat quality. It catches missing
recordings, absent held-out captures, frozen camera centers and poor point reprojection.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
import json
import math
from pathlib import Path
import statistics
from itertools import groupby
from typing import Any


def read_camera_centers(model: Path) -> dict[str, tuple[float, float, float]]:
    """Read COLMAP text camera centers, rejecting malformed or duplicate image records."""
    camera_ids = set()
    for line in (model / "cameras.txt").read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) < 5 or min(int(fields[2]), int(fields[3])) <= 0:
            raise ValueError("invalid COLMAP camera record")
        params = [float(value) for value in fields[4:]]
        if not all(math.isfinite(v) for v in params) or params[0] <= 0:
            raise ValueError("invalid COLMAP camera intrinsics")
        camera_ids.add(int(fields[0]))
    centers = {}
    with (model / "images.txt").open() as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            fields = line.rstrip("\n").split(maxsplit=9)
            if len(fields) != 10 or int(fields[8]) not in camera_ids:
                raise ValueError("invalid COLMAP registered image record")
            name = fields[9]
            if name in centers:
                raise ValueError("duplicate COLMAP registered image name")
            w, x, y, z, tx, ty, tz = [float(value) for value in fields[1:8]]
            if not all(math.isfinite(v) for v in (w, x, y, z, tx, ty, tz)):
                raise ValueError("nonfinite COLMAP image pose")
            norm = math.sqrt(w * w + x * x + y * y + z * z)
            if abs(norm - 1) > 1e-3:
                raise ValueError("invalid COLMAP image quaternion")
            w, x, y, z = [v / norm for v in (w, x, y, z)]
            # COLMAP stores camera_from_world. The center is -R.T @ translation.
            centers[name] = (
                -(
                    (1 - 2 * (y * y + z * z)) * tx
                    + 2 * (x * y + w * z) * ty
                    + 2 * (x * z - w * y) * tz
                ),
                -(
                    2 * (x * y - w * z) * tx
                    + (1 - 2 * (x * x + z * z)) * ty
                    + 2 * (y * z + w * x) * tz
                ),
                -(
                    2 * (x * z + w * y) * tx
                    + 2 * (y * z - w * x) * ty
                    + (1 - 2 * (x * x + y * y)) * tz
                ),
            )
            # Consume the paired observations line, including a valid empty line.
            if next(handle, None) is None:
                raise ValueError("COLMAP image observations line is missing")
    return centers


def _point_errors(model: Path) -> list[float]:
    """Read triangulated-point errors from the stable COLMAP text format."""
    errors = []
    with (model / "points3D.txt").open() as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            fields = line.split()
            if len(fields) < 12 or (len(fields) - 8) % 2:
                raise ValueError("invalid COLMAP triangulated point track")
            values = [float(value) for value in [*fields[1:4], fields[7]]]
            if not all(math.isfinite(v) for v in values) or values[-1] < 0:
                raise ValueError("invalid COLMAP point coordinates or reprojection error")
            errors.append(values[-1])
    return errors


def _center_extent(centers: Sequence[tuple[float, float, float]]) -> float:
    """Measure the camera-center bounding-box diagonal in model units."""
    if not centers:
        return 0.0
    extent = math.dist(
        [min(p[axis] for p in centers) for axis in range(3)],
        [max(p[axis] for p in centers) for axis in range(3)],
    )
    if not math.isfinite(extent):
        raise ValueError("camera-center extent must be finite")
    return extent


def assess_directional_coverage(
    expected_directions: Mapping[str, Sequence[str]],
    supported_images: Collection[str],
    *,
    min_direction_fraction: float,
    max_consecutive_missing: int,
) -> dict[str, Any]:
    """Screen capture-ordered views after registration or support filtering.

    The caller supplies each required direction in source capture order and binds
    the support set to the stage being checked. Include leading and trailing gaps.
    """
    if (
        not isinstance(expected_directions, Mapping)
        or not expected_directions
        or any(
            not isinstance(direction, str) or not direction
            for direction in expected_directions
        )
        or isinstance(min_direction_fraction, bool)
        or not math.isfinite(min_direction_fraction)
        or not 0 < min_direction_fraction <= 1
        or isinstance(max_consecutive_missing, bool)
        or not isinstance(max_consecutive_missing, int)
        or max_consecutive_missing < 0
    ):
        raise ValueError("invalid directional coverage policy")
    supported = set(supported_images)
    seen: set[str] = set()
    holds = []
    by_direction = {}
    for direction, names in sorted(expected_directions.items()):
        if (
            not isinstance(names, Sequence)
            or isinstance(names, (str, bytes))
            or not names
            or any(not isinstance(name, str) or not name for name in names)
            or len(set(names)) != len(names)
            or seen.intersection(names)
        ):
            raise ValueError("invalid or duplicate directional camera images")
        seen.update(names)
        count = sum(name in supported for name in names)
        fraction = count / len(names)
        gaps = groupby(names, key=lambda name: name not in supported)
        longest = max((sum(1 for _ in run) for missing, run in gaps if missing), default=0)
        if fraction < min_direction_fraction:
            holds.append("directional_coverage_incomplete:" + direction)
        if longest > max_consecutive_missing:
            holds.append("directional_coverage_gap:" + direction)
        by_direction[direction] = {
            "expected_views": len(names),
            "supported_views": count,
            "supported_fraction": fraction,
            "longest_missing_run": longest,
        }
    return {
        "status": "blocked" if holds else "directional_coverage_passed",
        "holds": sorted(holds),
        "by_direction": by_direction,
        "policy": {
            "min_direction_fraction": min_direction_fraction,
            "max_consecutive_missing": max_consecutive_missing,
        },
    }


def assess_camera_registration(
    expected_images: Sequence[Mapping[str, Any]],
    model: Path,
    *,
    min_source_fraction: float = 0.85,
    min_train_captures: int = 2,
    min_eval_captures: int = 1,
    min_points: int = 100,
    max_median_reprojection_error: float = 2.0,
    min_camera_center_extent: float = 1e-9,
    directional_policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Require source-level capture coverage and held-out poses in one sparse model.

    Expected rows bind an image name to source_id, physical_capture_id and train/eval split.
    All virtual views of one capture must share a split. Coverage counts capture positions,
    so four panorama views cannot conceal a missing part of the recording.
    A directional policy can also require a minimum fraction and a maximum missing run
    for each capture-ordered list of expected views.
    """
    if (
        isinstance(min_source_fraction, bool)
        or not math.isfinite(min_source_fraction)
        or not 0 < min_source_fraction <= 1
        or any(
            isinstance(v, bool) or not isinstance(v, int) or v < 1
            for v in (min_train_captures, min_eval_captures, min_points)
        )
        or not math.isfinite(max_median_reprojection_error)
        or max_median_reprojection_error <= 0
        or not math.isfinite(min_camera_center_extent)
        or min_camera_center_extent <= 0
    ):
        raise ValueError("invalid camera registration policy")
    expected: dict[str, Mapping[str, Any]] = {}
    split_by_capture: dict[tuple[str, str], str] = {}
    for row in expected_images:
        name, source, capture, split = (
            row[k] for k in ("name", "source_id", "physical_capture_id", "split")
        )
        if (
            not all(isinstance(v, str) and v for v in (name, source, capture))
            or split not in {"train", "eval"}
            or name in expected
        ):
            raise ValueError("invalid or duplicate expected camera image")
        key = (source, capture)
        if key in split_by_capture and split_by_capture[key] != split:
            raise ValueError("one physical capture appears in both train and evaluation")
        split_by_capture[key] = split
        expected[name] = row
    if not expected:
        raise ValueError("camera registration requires expected source images")
    centers = read_camera_centers(model)
    errors = _point_errors(model)
    registered = set(centers) & set(expected)
    captures: dict[str, set[str]] = defaultdict(set)
    for name in registered:
        row = expected[name]
        captures[row["source_id"]].add(row["physical_capture_id"])
    holds = []
    by_source = {}
    for source in sorted({source for source, _ in split_by_capture}):
        total = {capture for s, capture in split_by_capture if s == source}
        found = captures[source]
        split_counts = {
            split: sum(split_by_capture[(source, c)] == split for c in found)
            for split in ("train", "eval")
        }
        expected_split_counts = {
            split: sum(split_by_capture[(source, c)] == split for c in total)
            for split in ("train", "eval")
        }
        split_fractions = {
            split: split_counts[split] / expected_split_counts[split]
            if expected_split_counts[split]
            else 0.0
            for split in ("train", "eval")
        }
        fraction = len(found) / len(total)
        source_names = {name for name, row in expected.items() if row["source_id"] == source}
        registered_names = source_names & registered
        view_fraction = len(registered_names) / len(source_names)
        source_extent = _center_extent([centers[name] for name in registered_names])
        if source_extent < min_camera_center_extent:
            holds.append("source_camera_centers_have_no_extent:" + source)
        if fraction < min_source_fraction:
            holds.append("source_registration_incomplete:" + source)
        if view_fraction < min_source_fraction:
            holds.append("source_view_registration_incomplete:" + source)
        if split_counts["train"] < min_train_captures:
            holds.append("training_captures_missing:" + source)
        if split_counts["eval"] < min_eval_captures:
            holds.append("evaluation_captures_missing:" + source)
        for split, label in (("train", "training"), ("eval", "evaluation")):
            if split_fractions[split] < min_source_fraction:
                holds.append(label + "_capture_coverage_incomplete:" + source)
        by_source[source] = {
            "expected_captures": len(total),
            "registered_captures": len(found),
            "registered_fraction": fraction,
            "expected_images": len(source_names),
            "registered_images": len(registered_names),
            "registered_view_fraction": view_fraction,
            "split_captures": split_counts,
            "expected_split_captures": expected_split_counts,
            "split_registered_fractions": split_fractions,
            "camera_center_extent_model_units": source_extent,
        }
    if set(centers) - set(expected):
        holds.append("unexpected_registered_images")
    if len(errors) < min_points:
        holds.append("insufficient_triangulated_points")
    median_error = statistics.median(errors) if errors else None
    if median_error is not None and median_error > max_median_reprojection_error:
        holds.append("high_median_reprojection_error")
    extent = _center_extent([centers[name] for name in registered])
    if extent < min_camera_center_extent:
        holds.append("camera_centers_have_no_extent")
    directional = None
    if directional_policy is not None:
        if (
            not isinstance(directional_policy, Mapping)
            or not {"expected_directions", "min_direction_fraction", "max_consecutive_missing"}
            <= directional_policy.keys()
        ):
            raise ValueError("invalid directional registration policy")
        directions = directional_policy["expected_directions"]
        directional = assess_directional_coverage(
            directions,
            registered,
            min_direction_fraction=directional_policy["min_direction_fraction"],
            max_consecutive_missing=directional_policy["max_consecutive_missing"],
        )
        if any(name not in expected for names in directions.values() for name in names):
            raise ValueError("directional policy refers to an unexpected camera image")
        holds.extend(directional["holds"])
    return {
        "schema_version": 1,
        "status": "blocked" if holds else "registration_screen_passed",
        "holds": sorted(holds),
        "registered_image_fraction": len(registered) / len(expected),
        "expected_images": len(expected),
        "registered_images": len(registered),
        "by_source": by_source,
        **({"directional_coverage": directional} if directional is not None else {}),
        "triangulated_points": len(errors),
        "median_reprojection_error_px": median_error,
        "camera_center_extent_model_units": extent,
        "policy": {
            "min_source_fraction": min_source_fraction,
            "min_train_captures": min_train_captures,
            "min_eval_captures": min_eval_captures,
            "min_points": min_points,
            "max_median_reprojection_error_px": max_median_reprojection_error,
            "min_camera_center_extent_model_units": min_camera_center_extent,
        },
        "geometry_quality": "unverified",
        "splat_quality": "not_evaluated",
    }


def main() -> int:
    """Write a camera-screen receipt and return nonzero when training must be held."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--min-source-fraction", type=float, default=0.85)
    parser.add_argument("--min-train-captures", type=int, default=2)
    parser.add_argument("--min-eval-captures", type=int, default=1)
    parser.add_argument("--min-points", type=int, default=100)
    parser.add_argument("--max-median-reprojection-error", type=float, default=2)
    parser.add_argument("--min-camera-center-extent", type=float, default=1e-9)
    parser.add_argument(
        "--directional-policy",
        type=Path,
        help="JSON policy for ordered views, minimum support and maximum missing run",
    )
    args = vars(parser.parse_args())
    expected = json.loads(args.pop("expected").read_text())
    output = args.pop("output")
    directional_policy = args.pop("directional_policy")
    if directional_policy is not None:
        policy = json.loads(directional_policy.read_text())
        if not isinstance(policy, dict):
            parser.error("--directional-policy must contain a JSON object")
        args["directional_policy"] = policy
    result = assess_camera_registration(expected, **args)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    return 2 if result["holds"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
