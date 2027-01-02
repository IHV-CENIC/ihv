"""Add pose-guided matches to a copy of a COLMAP database for pairs it did not verify.

The poses of a registered model stay fixed, so each pair of views has a known fundamental
matrix. The matcher compares SIFT descriptors only between keypoints that lie within a pixel
band of each other's epipolar line. Inside the band it keeps COLMAP's matching rules: a
best-to-second distance ratio, a distance limit and a cross-check. Dense repeated texture,
such as foliage close to the camera, fails the global ratio test, but inside the band the
true match is usually unique.

A pair that reaches the match floor becomes a calibrated two-view geometry with the
pose-derived F, E and relative pose. The stage changes only same-direction pairs within a
capture gap that the database does not hold as calibrated. A pair with a held-out view never
changes, so the held-out audit stays independent. Fixed-pose triangulation of the new
database is the next stage.
"""

from __future__ import annotations

import argparse
from collections.abc import Collection, Iterator, Mapping, Sequence
from contextlib import closing, nullcontext
import json
import math
import multiprocessing
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any

import numpy as np

from ingestion.workflows.splat_colmap_inputs import image_poses
from ingestion.workflows.splat_geometry import cameras
from ingestion.workflows.splat_holdout_audit import (
    DEFAULT_NAME_PATTERN,
    ViewRole,
    view_roles_from_names,
    views_by_direction,
)

PAIR_BASE = 2147483647
CALIBRATED = 2
DEFAULT_POLICY: dict[str, float] = {
    "band_px": 4.0,
    "max_ratio": 0.8,
    "max_distance": 0.7,
    "min_matches": 15,
    "max_gap": 5,
}
_BLOCK = 1024
_PROGRESS_EVERY = 10
_DATA: dict[str, Any] = {}

Pose = tuple[np.ndarray, np.ndarray, np.ndarray]


def _policy(policy: Mapping[str, Any] | None) -> dict[str, float]:
    unknown = set(policy or {}) - set(DEFAULT_POLICY)
    if unknown:
        raise ValueError(f"unknown guided matching policy keys: {sorted(unknown)}")
    rules = {**DEFAULT_POLICY, **(policy or {})}
    integers = ("min_matches", "max_gap")
    for key, value in rules.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, int if key in integers else (int, float))
            or not math.isfinite(value)
            or value <= 0
            or (key == "max_ratio" and value > 1)
        ):
            raise ValueError(f"invalid guided matching policy value: {key}")
    return rules


def fundamental(first: Pose, second: Pose) -> np.ndarray:
    """Return F with x2^T F x1 = 0 for pixels of two (R, t, K) views, x_cam = R X + t."""
    (r1, t1, k1), (r2, t2, k2) = first, second
    rotation = r2 @ r1.T
    tx, ty, tz = t2 - rotation @ t1
    skew = np.array([[0, -tz, ty], [tz, 0, -tx], [-ty, tx, 0]])
    return np.linalg.inv(k2).T @ skew @ rotation @ np.linalg.inv(k1)


def normalized(descriptors: np.ndarray) -> np.ndarray:
    """Return float32 descriptors scaled to unit length."""
    values = descriptors.astype(np.float32)
    return values / np.maximum(np.linalg.norm(values, axis=1, keepdims=True), 1e-12)


def _homogeneous(points: np.ndarray) -> np.ndarray:
    return np.hstack([points, np.ones((len(points), 1))])


def _unit_lines(lines: np.ndarray) -> np.ndarray:
    """Scale lines so that a x + b y + c is the signed distance in pixels."""
    scale = np.maximum(np.hypot(lines[:, 0], lines[:, 1]), 1e-12)
    return (lines / scale[:, None]).astype(np.float32)


def _band_pairs(
    f: np.ndarray, x1: np.ndarray, x2: np.ndarray, band: float
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Yield (i, j) index arrays of keypoints within the band of each other's epipolar line."""
    h1, h2 = _homogeneous(x1).astype(np.float32), _homogeneous(x2).astype(np.float32)
    lines_in_second = _unit_lines(_homogeneous(x1) @ f.T)
    lines_in_first = _unit_lines(_homogeneous(x2) @ f)
    for start in range(0, len(x1), _BLOCK):
        stop = min(start + _BLOCK, len(x1))
        rows, columns = np.nonzero(np.abs(lines_in_second[start:stop] @ h2.T) <= band)
        rows += start
        back = np.abs(np.einsum("ij,ij->i", h1[rows], lines_in_first[columns])) <= band
        yield rows[back], columns[back]


def _first_two(keys: np.ndarray, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return, per key, the index of the largest value and the second largest value."""
    order = np.lexsort((-values, keys))
    keys, values = keys[order], values[order]
    first = np.flatnonzero(np.r_[True, keys[1:] != keys[:-1]])
    second = np.full(len(first), -np.inf)
    following = first + 1
    has = following < len(keys)
    has[has] = keys[following[has]] == keys[first[has]]
    second[has] = values[following[has]]
    return order[first], second


def guided_matches(
    f: np.ndarray,
    x1: np.ndarray,
    x2: np.ndarray,
    d1: np.ndarray,
    d2: np.ndarray,
    *,
    band_px: float,
    max_ratio: float,
    max_distance: float,
) -> np.ndarray:
    """Return (i, j) index pairs that match by unit descriptor inside the epipolar band.

    Descriptor distances are computed only for keypoint pairs inside the band. The ratio test
    compares the best and second-best candidates inside the band, and a cross-check keeps a
    match only when it is also the best band candidate for the second keypoint.
    """
    parts = [
        (rows, columns, np.einsum("ij,ij->i", d1[rows], d2[columns]))
        for rows, columns in _band_pairs(f, x1, x2, band_px)
    ]
    if not sum(len(part[0]) for part in parts):
        return np.empty((0, 2), int)
    rows, columns, score = (np.concatenate(values) for values in zip(*parts))
    best, second = _first_two(rows, score)
    best_distance = np.sqrt(np.maximum(2 - 2 * score[best], 0))
    second_distance = np.where(
        np.isfinite(second), np.sqrt(np.maximum(2 - 2 * second, 0)), np.inf
    )
    passed = (best_distance <= max_distance) & (best_distance <= max_ratio * second_distance)
    column_best, _ = _first_two(columns, score)
    column_owner = np.full(len(x2), -1)
    column_owner[columns[column_best]] = rows[column_best]
    mutual = column_owner[columns[best]] == rows[best]
    keep = best[passed & mutual]
    return np.column_stack([rows[keep], columns[keep]])


def candidate_pairs(
    roles: Mapping[str, ViewRole],
    ids: Mapping[str, int],
    calibrated: Collection[int],
    *,
    directions: Sequence[str],
    max_gap: int,
) -> tuple[dict[str, dict[int, dict[str, int]]], list[tuple[str, int, int, int]]]:
    """Return pair counts by direction and gap, and (direction, gap, id1, id2) candidates.

    The gap counts positions among one direction's model views in capture order. A candidate
    joins two training views and is not yet a calibrated pair. ``id1`` is below ``id2``.
    """
    counts: dict[str, dict[int, dict[str, int]]] = {}
    candidates = []
    if not directions:
        return counts, []
    grouped = views_by_direction(roles, ids, set(directions))
    for direction in directions:
        ordered = grouped.get(direction)
        if not ordered:
            raise ValueError(f"no model views in direction {direction}")
        gaps = {
            gap: dict.fromkeys(("pairs", "held_out", "calibrated", "candidates", "added"), 0)
            for gap in range(1, max_gap + 1)
        }
        views = [(ids[name], roles[name].split == "eval") for name in ordered]
        for index, (a, held_a) in enumerate(views):
            for gap, (b, held_b) in enumerate(views[index + 1 : index + 1 + max_gap], start=1):
                first, second = (a, b) if a < b else (b, a)
                row = gaps[gap]
                row["pairs"] += 1
                if held_a or held_b:
                    row["held_out"] += 1
                elif PAIR_BASE * first + second in calibrated:
                    row["calibrated"] += 1
                else:
                    row["candidates"] += 1
                    candidates.append((direction, gap, first, second))
        counts[direction] = gaps
    return counts, candidates


def _quaternion(r: np.ndarray) -> np.ndarray:
    """Return the unit (w, x, y, z) quaternion of a rotation matrix."""
    if np.trace(r) > 0:
        s = 2 * np.sqrt(1 + np.trace(r))
        q = [s / 4, (r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s]
    else:
        i = int(np.argmax(np.diag(r)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = 2 * np.sqrt(1 + r[i, i] - r[j, j] - r[k, k])
        q = [(r[k, j] - r[j, k]) / s, 0.0, 0.0, 0.0]
        q[1 + i], q[1 + j], q[1 + k] = s / 4, (r[i, j] + r[j, i]) / s, (r[i, k] + r[k, i]) / s
    values = np.asarray(q, np.float64)
    return values / np.linalg.norm(values)


def _geometry_values(first: Pose, second: Pose, matches: np.ndarray) -> dict[str, Any]:
    """Return the calibrated two_view_geometries values of a pose-guided pair."""
    rotation = second[0] @ first[0].T
    translation = second[1] - rotation @ first[1]
    f = fundamental(first, second)
    return {
        "rows": len(matches),
        "cols": 2,
        "data": np.ascontiguousarray(matches, np.uint32).tobytes(),
        "config": CALIBRATED,
        "F": f.astype(np.float64).tobytes(),
        "E": (second[2].T @ f @ first[2]).astype(np.float64).tobytes(),
        "H": np.eye(3).tobytes(),
        "qvec": _quaternion(rotation).tobytes(),
        "tvec": (translation / np.linalg.norm(translation)).tobytes(),
    }


def _match(task: tuple[str, int, int, int]) -> np.ndarray:
    _, _, first, second = task
    poses, keypoints, descriptors = _DATA["poses"], _DATA["keypoints"], _DATA["descriptors"]
    rules = _DATA["rules"]
    return guided_matches(
        fundamental(poses[first], poses[second]),
        keypoints[first],
        keypoints[second],
        descriptors[first],
        descriptors[second],
        band_px=rules["band_px"],
        max_ratio=rules["max_ratio"],
        max_distance=rules["max_distance"],
    )


def _model_poses(model: Path) -> dict[str, Pose]:
    intrinsics = {}
    for camera_id, values in cameras(model).items():
        if len(values) != 6:
            raise ValueError("guided matching supports pinhole cameras only")
        _, _, fx, fy, cx, cy = values
        intrinsics[camera_id] = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
    poses = {}
    for row in image_poses(model).values():
        r = np.asarray(row["rotation"])
        poses[row["image"]] = (r, -r @ np.asarray(row["center"]), intrinsics[row["camera_id"]])
    return poses


def _closed_database_uri(database: Path) -> str:
    """Return a read-only URI for a closed database, which may sit on a read-only volume.

    SQLite needs write access to open a write-ahead-log database even for reading, so the
    URI marks the file immutable. That is safe only when no log data is waiting to merge.
    """
    log = Path(f"{database}-wal")
    if log.exists() and log.stat().st_size:
        raise ValueError(
            f"{database} has an unmerged write-ahead log; close the database first"
        )
    return database.resolve().as_uri() + "?mode=ro&immutable=1"


def _read_database(database: Path, names: Collection[str]) -> tuple[dict[str, int], set[int]]:
    uri = _closed_database_uri(database)
    with closing(sqlite3.connect(uri, uri=True)) as db:
        ids = {
            image: ident
            for ident, image in db.execute("SELECT image_id, name FROM images")
            if image in names
        }
        calibrated = {
            pair
            for pair, config, rows in db.execute(
                "SELECT pair_id, config, rows FROM two_view_geometries"
            )
            if config == CALIBRATED and rows
        }
    missing = set(names) - set(ids)
    if missing:
        raise ValueError(f"{len(missing)} model views are missing from the database")
    return ids, calibrated


def _read_features(
    database: Path, wanted: Collection[int]
) -> tuple[dict[int, np.ndarray], dict[int, np.ndarray]]:
    uri = _closed_database_uri(database)
    keypoints, descriptors = {}, {}
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for ident, rows, cols, data in db.execute(
            "SELECT image_id, rows, cols, data FROM keypoints"
        ):
            if ident in wanted:
                values = np.frombuffer(data, np.float32).reshape(rows, cols)
                keypoints[ident] = values[:, :2].astype(float)
        for ident, rows, cols, data in db.execute(
            "SELECT image_id, rows, cols, data FROM descriptors"
        ):
            if ident in wanted:
                dtype = np.uint8 if len(data) == rows * cols else np.float32
                descriptors[ident] = normalized(np.frombuffer(data, dtype).reshape(rows, cols))
    if set(wanted) - set(keypoints) or set(wanted) - set(descriptors):
        raise ValueError("candidate views lack keypoints or descriptors")
    return keypoints, descriptors


def add_guided_matches(
    database: Path,
    model: Path,
    output: Path,
    *,
    directions: Sequence[str],
    name_pattern: str = DEFAULT_NAME_PATTERN,
    policy: Mapping[str, Any] | None = None,
    workers: int = 1,
) -> dict[str, Any]:
    """Write a new database with calibrated pose-guided pairs and return the report.

    The input database is read only. The output must not exist; the stage writes a
    partial file beside it and links it into place only when every pair is written.
    """
    rules = _policy(policy)
    if output.exists():
        raise FileExistsError(output)
    poses_by_name = _model_poses(model)
    roles = view_roles_from_names(poses_by_name, name_pattern)
    ids, calibrated = _read_database(database, poses_by_name)
    counts, candidates = candidate_pairs(
        roles, ids, calibrated, directions=directions, max_gap=int(rules["max_gap"])
    )
    wanted = {ident for *_, a, b in candidates for ident in (a, b)}
    keypoints, descriptors = _read_features(database, wanted)
    by_id = {ids[image]: pose for image, pose in poses_by_name.items()}
    _DATA.update(poses=by_id, keypoints=keypoints, descriptors=descriptors, rules=rules)
    print("GUIDED_CANDIDATES", len(candidates), "views", len(wanted), flush=True)
    results: list[np.ndarray] = []
    try:
        with (
            multiprocessing.get_context("fork").Pool(workers)
            if workers > 1
            else nullcontext(None) as pool
        ):
            matched_pairs = pool.imap(_match, candidates) if pool else map(_match, candidates)
            for done, matches in enumerate(matched_pairs, start=1):
                results.append(matches)
                if done % _PROGRESS_EVERY == 0 or done == len(candidates):
                    print("GUIDED_PROGRESS", done, "of", len(candidates), flush=True)
    finally:
        _DATA.clear()
    partial = output.with_name(f".{output.name}.partial-{os.getpid()}")
    with closing(sqlite3.connect(_closed_database_uri(database), uri=True)) as source:
        with closing(sqlite3.connect(partial)) as target:
            source.backup(target)
    added = matched = 0
    try:
        with closing(sqlite3.connect(partial)) as target:
            columns = [
                row[1] for row in target.execute("PRAGMA table_info(two_view_geometries)")
            ]
            with target:
                for (direction, gap, first, second), matches in zip(candidates, results):
                    if len(matches) < rules["min_matches"]:
                        continue
                    values = {
                        "pair_id": PAIR_BASE * first + second,
                        **_geometry_values(by_id[first], by_id[second], matches),
                    }
                    if set(columns) != set(values):
                        raise ValueError(f"unexpected two_view_geometries columns: {columns}")
                    target.execute(
                        f"INSERT OR REPLACE INTO two_view_geometries ({','.join(columns)}) "
                        f"VALUES ({','.join('?' * len(columns))})",
                        [values[column] for column in columns],
                    )
                    counts[direction][gap]["added"] += 1
                    added += 1
                    matched += len(matches)
            # The backup copies the input's log mode. A rollback journal lets the next
            # stage read the output from a read-only volume.
            target.execute("PRAGMA journal_mode=DELETE")
        os.link(partial, output)
    finally:
        partial.unlink(missing_ok=True)
    return {
        "directions": {
            direction: {str(gap): row for gap, row in gaps.items()}
            for direction, gaps in counts.items()
        },
        "candidates": len(candidates),
        "added_pairs": added,
        "added_matches": matched,
        "policy": rules,
        "output": str(output),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Write the guided database and print its summary."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("database", type=Path, help="COLMAP database with SIFT features")
    parser.add_argument("model", type=Path, help="registered COLMAP binary model")
    parser.add_argument("output", type=Path, help="new database path; must not exist")
    parser.add_argument("--direction", action="append", required=True, dest="directions")
    parser.add_argument("--name-pattern", default=DEFAULT_NAME_PATTERN)
    parser.add_argument("--policy", type=Path, help="JSON object of matching rules")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    policy = None if args.policy is None else json.loads(args.policy.read_text())
    report = add_guided_matches(
        args.database,
        args.model,
        args.output,
        directions=args.directions,
        name_pattern=args.name_pattern,
        policy=policy,
        workers=args.workers,
    )
    if args.report is not None:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    summary = {key: report[key] for key in ("candidates", "added_pairs", "added_matches")}
    print("GUIDED_MATCHING", json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
