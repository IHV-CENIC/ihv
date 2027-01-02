"""Score held-out views against training-only tracks and gate a patch by view direction.

The audit keeps the model poses fixed. It rebuilds each point from its training
observations alone and measures where that point lands in each held-out view. A
held-out view passes with enough such observations and a low 90th-percentile error.
The gate adds the directional coverage screen of the admitted views, so one weak
direction holds the patch even when the others are strong.

Image names carry each view's role. A name pattern with the named groups
``direction``, ``capture`` and ``split`` reads them. The default pattern matches
``view-01/eval_capture_010378.jpg``. Nerfstudio's filename evaluation mode already
requires "eval" in held-out names, so the split stays visible to the trainer.
"""

from __future__ import annotations

import argparse
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

import numpy as np

from ingestion.workflows.splat_camera_registration import assess_directional_coverage
from ingestion.workflows.splat_geometry import INVALID, cameras, name_bytes, read, rotation

SPLITS = ("train", "eval")
DEFAULT_NAME_PATTERN = (
    r"^(?P<direction>[^/]+)/(?P<split>train|eval)_capture_(?P<capture>\d+)\.[A-Za-z0-9]+$"
)
DEFAULT_AUDIT_POLICY: dict[str, float] = {
    "min_training_captures": 3,
    "min_triangulation_degrees": 2.0,
    "max_track_rms_px": 2.0,
    "min_holdout_observations": 50,
    "max_holdout_p90_px": 4.0,
}
DEFAULT_GATE_POLICY: dict[str, float] = {
    "min_direction_fraction": 0.85,
    "max_consecutive_missing": 2,
    "min_holdout_pass_fraction": 5 / 6,
}
_INTEGER_RULES = {
    "min_training_captures",
    "min_holdout_observations",
    "max_consecutive_missing",
}
_POINT2D = np.dtype([("uv", "<f8", (2,)), ("id", "<u8")])


@dataclass(frozen=True)
class ViewRole:
    """Where one image sits in the patch: its view direction, capture order and split."""

    direction: str
    capture: int
    split: str


def view_roles_from_names(
    names: Iterable[str], pattern: str = DEFAULT_NAME_PATTERN
) -> dict[str, ViewRole]:
    """Read each image's direction, capture and split from its name, or reject the set."""
    regex = re.compile(pattern)
    if not {"direction", "capture", "split"} <= set(regex.groupindex):
        raise ValueError("the view pattern needs direction, capture and split groups")
    roles: dict[str, ViewRole] = {}
    for image in names:
        match = regex.fullmatch(image)
        if match is None or match["split"] not in SPLITS or not match["direction"]:
            raise ValueError(f"image name does not match the view pattern: {image}")
        roles[image] = ViewRole(match["direction"], int(match["capture"]), match["split"])
    if len({(role.direction, role.capture) for role in roles.values()}) != len(roles):
        raise ValueError("the view set needs one view per direction and capture")
    return roles


def views_by_direction(
    roles: Mapping[str, ViewRole], images: Iterable[str], directions: set[str] | None = None
) -> dict[str, list[str]]:
    """Group images in capture order, optionally limiting the result to selected directions."""
    grouped: dict[str, list[str]] = {}
    for image in images:
        direction = roles[image].direction
        if directions is None or direction in directions:
            grouped.setdefault(direction, []).append(image)
    for group in grouped.values():
        group.sort(key=lambda image: roles[image].capture)
    return grouped


def _policy(defaults: Mapping[str, float], policy: Mapping[str, Any] | None, kind: str):
    merged = dict(defaults)
    unknown = set(policy or {}) - set(defaults)
    if unknown:
        raise ValueError(f"unknown {kind} policy keys: {sorted(unknown)}")
    merged.update(policy or {})
    for key, value in merged.items():
        integer = key in _INTEGER_RULES
        if (
            isinstance(value, bool)
            or not isinstance(value, int if integer else (int, float))
            or not math.isfinite(value)
            or value < 0
            or (key.endswith("_fraction") and not 0 < value <= 1)
        ):
            raise ValueError(f"invalid {kind} policy value: {key}")
    return merged


def _observations(
    model: Path,
) -> Iterator[tuple[str, int, np.ndarray, np.ndarray, np.ndarray]]:
    """Yield (name, camera id, rotation, center, valid 2D observations) per model image."""
    with (model / "images.bin").open("rb") as handle:
        for _ in range(read(handle, "Q")[0]):
            row = read(handle, "IdddddddI")
            image = name_bytes(handle).decode()
            count = read(handle, "Q")[0]
            raw = handle.read(_POINT2D.itemsize * count)
            if len(raw) != _POINT2D.itemsize * count:
                raise ValueError("Truncated image observations")
            data = np.frombuffer(raw, dtype=_POINT2D)
            r = np.asarray(rotation(row[1:5])).reshape(3, 3)
            yield image, row[8], r, -r.T @ np.asarray(row[5:8]), data[data["id"] != INVALID]
        if handle.read(1):
            raise ValueError("Extra image-model bytes")


def _project(r: np.ndarray, center: np.ndarray, k: np.ndarray, point: np.ndarray):
    local = r @ (point - center)
    if local[2] <= 0:
        return None
    return np.array([local[0] / local[2] * k[0] + k[2], local[1] / local[2] * k[1] + k[3]])


def audit_holdouts(
    model: Path, roles: Mapping[str, ViewRole], *, policy: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Score each held-out view of a fixed-pose model against training-only points.

    A track counts when its training views span enough captures and a wide enough angle,
    and the point rebuilt from them reprojects into those views within the track limit.
    Held-out views listed in ``roles`` but absent from the model fail as unregistered.
    """
    rules = _policy(DEFAULT_AUDIT_POLICY, policy, "audit")
    intrinsics = {}
    for camera_id, values in cameras(model).items():
        if len(values) != 6:
            raise ValueError("the held-out audit supports pinhole cameras only")
        intrinsics[camera_id] = np.asarray(values[2:6])
    views: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    tracks: dict[int, list[tuple[str, np.ndarray]]] = {}
    for image, camera_id, r, center, data in _observations(model):
        if image not in roles:
            raise ValueError(f"model image has no view role: {image}")
        views[image] = (r, center, intrinsics[camera_id])
        for uv, point in zip(data["uv"], data["id"].tolist()):
            tracks.setdefault(point, []).append((image, uv))
    errors: dict[str, list[float]] = {
        image: [] for image, role in roles.items() if role.split == "eval"
    }
    support = dict.fromkeys(views, 0)
    cosine = math.cos(math.radians(rules["min_triangulation_degrees"]))
    triangulated = 0
    for track in tracks.values():
        train = [(image, uv) for image, uv in track if roles[image].split == "train"]
        if len({roles[image].capture for image, _ in train}) < rules["min_training_captures"]:
            continue
        pixels = np.array([uv for _, uv in train])
        k = np.array([views[image][2] for image, _ in train])
        rotations = np.array([views[image][0] for image, _ in train])
        centers = np.array([views[image][1] for image, _ in train])
        rays = np.column_stack(
            [(pixels[:, 0] - k[:, 2]) / k[:, 0], (pixels[:, 1] - k[:, 3]) / k[:, 1]]
            + [np.ones(len(train))]
        )
        rays = np.einsum("nji,nj->ni", rotations, rays)
        rays /= np.linalg.norm(rays, axis=1, keepdims=True)
        if np.min(rays @ rays.T) > cosine:
            continue
        perpendicular = np.eye(3) - rays[:, :, None] * rays[:, None, :]
        point = np.linalg.solve(
            perpendicular.sum(axis=0), np.einsum("nij,nj->i", perpendicular, centers)
        )
        local = np.einsum("nij,nj->ni", rotations, point - centers)
        if (local[:, 2] <= 0).any():
            continue
        predicted = local[:, :2] / local[:, 2:] * k[:, :2] + k[:, 2:]
        if (
            np.sqrt(np.square(predicted - pixels).sum(axis=1).mean())
            > rules["max_track_rms_px"]
        ):
            continue
        triangulated += 1
        for image, _ in train:
            support[image] += 1
        for image, uv in track:
            if roles[image].split != "eval":
                continue
            r, center, k_view = views[image]
            projected = _project(r, center, k_view, point)
            if projected is not None:
                errors[image].append(float(np.linalg.norm(projected - uv)))
                support[image] += 1
    directions: dict[str, Any] = {}
    registered = views_by_direction(roles, views)
    evaluation = views_by_direction(roles, errors)
    for direction in sorted({role.direction for role in roles.values()}):
        ordered = registered.get(direction, [])
        holdouts = {}
        for image in evaluation.get(direction, []):
            values = errors[image]
            p90 = float(np.quantile(values, 0.9)) if values else None
            holdouts[image] = {
                "registered": image in views,
                "observations": len(values),
                "p90_error_px": None if p90 is None else round(p90, 3),
                "passes": len(values) >= rules["min_holdout_observations"]
                and p90 is not None
                and p90 <= rules["max_holdout_p90_px"],
            }
        supported = [support[image] >= rules["min_holdout_observations"] for image in ordered]
        longest = run = 0
        for ok in supported:
            run = 0 if ok else run + 1
            longest = max(longest, run)
        directions[direction] = {
            "views": len(ordered),
            "views_with_supported_observations": sum(supported),
            "longest_run_below_support": longest,
            "passing_holdouts": sum(row["passes"] for row in holdouts.values()),
            "holdouts": holdouts,
        }
    return {
        "triangulated_training_tracks": triangulated,
        "directions": directions,
        "policy": rules,
    }


def assess_holdout_gate(
    audit: Mapping[str, Any],
    roles: Mapping[str, ViewRole],
    supported_images: Collection[str],
    *,
    holdout_directions: Sequence[str],
    policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Hold the patch when a direction lacks admitted views or passing held-out views.

    ``supported_images`` is the admitted view set of the stage being checked. A held-out
    view counts only when it is admitted and passes the audit.
    """
    rules = _policy(DEFAULT_GATE_POLICY, policy, "gate")
    expected = views_by_direction(roles, roles)
    if not holdout_directions or set(holdout_directions) - set(expected):
        raise ValueError("every holdout direction must be a view direction of the patch")
    report = assess_directional_coverage(
        expected,
        supported_images,
        min_direction_fraction=rules["min_direction_fraction"],
        max_consecutive_missing=rules["max_consecutive_missing"],
    )
    admitted = set(supported_images)
    for direction in holdout_directions:
        rows = audit["directions"][direction]["holdouts"]
        held = [image for image in expected[direction] if roles[image].split == "eval"]
        if set(held) != set(rows):
            raise ValueError("the audit and the gate use different held-out views")
        passing = [image for image in held if image in admitted and rows[image]["passes"]]
        entry = report["by_direction"][direction]
        entry["expected_holdouts"] = len(held)
        entry["passing_holdouts"] = len(passing)
        if not held:
            report["holds"].append("independent_directional_holdouts_missing:" + direction)
        # The tolerance keeps a fraction such as 5/6, stored as a decimal, exact.
        elif len(passing) < rules["min_holdout_pass_fraction"] * len(held) - 1e-9:
            report["holds"].append("independent_directional_holdouts_incomplete:" + direction)
    report["holds"].sort()
    report["status"] = "blocked" if report["holds"] else "passed"
    report["policy"] = {**rules, "holdout_directions": list(holdout_directions)}
    return report


def main(argv: Sequence[str] | None = None) -> int:
    """Write the audit and gate report for one model; return 1 when the gate holds."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model", type=Path, help="COLMAP binary model with fixed poses")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--holdout-direction", action="append", required=True, dest="holdout_directions"
    )
    parser.add_argument(
        "--views", type=Path, help="expected image names, one per line; default: the model"
    )
    parser.add_argument(
        "--supported", type=Path, help="admitted image names, one per line; default: the model"
    )
    parser.add_argument("--name-pattern", default=DEFAULT_NAME_PATTERN)
    parser.add_argument("--policy", type=Path, help="JSON object of audit and gate rules")
    args = parser.parse_args(argv)
    registered = [image for image, *_ in _observations(args.model)]
    expected = registered if args.views is None else args.views.read_text().split()
    roles = view_roles_from_names(expected, args.name_pattern)
    supported = registered if args.supported is None else args.supported.read_text().split()
    policy = {} if args.policy is None else json.loads(args.policy.read_text())
    audit_rules = {key: policy[key] for key in policy if key in DEFAULT_AUDIT_POLICY}
    gate_rules = {key: policy[key] for key in policy if key not in DEFAULT_AUDIT_POLICY}
    audit = audit_holdouts(args.model, roles, policy=audit_rules)
    gate = assess_holdout_gate(
        audit, roles, supported, holdout_directions=args.holdout_directions, policy=gate_rules
    )
    args.output.write_text(json.dumps({"audit": audit, "gate": gate}, indent=2) + "\n")
    print("HOLDOUT_GATE", json.dumps({"status": gate["status"], "holds": gate["holds"]}))
    return 0 if gate["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
