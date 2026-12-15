"""Confirm that a rebuilt COLMAP model kept the fixed poses and cameras of its input model.

Fixed-pose triangulation must change only the points. This check reads the image poses of
both binary models and reports the largest rotation angle and camera-center shift. It also
requires the camera and rig files of the input to be byte-identical in the rebuild. It uses
only the standard library, so it runs in the COLMAP runner image, which has no NumPy.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import math
import os
from pathlib import Path
import sys

from ingestion.workflows.splat_geometry import name_bytes, read, rotation

FIXED_FILES = ("cameras.bin", "rigs.bin")
Pose = tuple[tuple[float, ...], tuple[float, ...]]


def read_fixed_poses(model: Path) -> dict[str, Pose]:
    """Return {name: (unit quaternion w, x, y, z; translation)} and skip the observations."""
    poses: dict[str, Pose] = {}
    with (model / "images.bin").open("rb") as handle:
        size = os.fstat(handle.fileno()).st_size
        for _ in range(read(handle, "Q")[0]):
            row = read(handle, "IdddddddI")
            image = name_bytes(handle).decode()
            handle.seek(24 * read(handle, "Q")[0], os.SEEK_CUR)
            if image in poses:
                raise ValueError(f"duplicate image name: {image}")
            norm = math.sqrt(sum(value * value for value in row[1:5]))
            poses[image] = (tuple(value / norm for value in row[1:5]), tuple(row[5:8]))
        if handle.tell() != size:
            raise ValueError("Truncated or extra image-model bytes")
    return poses


def _center(pose: Pose) -> tuple[float, float, float]:
    """Return the camera center -R^T t."""
    r = rotation(pose[0])
    t = pose[1]
    return (
        -(r[0] * t[0] + r[3] * t[1] + r[6] * t[2]),
        -(r[1] * t[0] + r[4] * t[1] + r[7] * t[2]),
        -(r[2] * t[0] + r[5] * t[1] + r[8] * t[2]),
    )


def pose_change(first: Path, second: Path, *, subset: bool = False) -> dict[str, float | int]:
    """Return the largest rotation angle in degrees and center shift between two models.

    The angle uses the quaternion chord, 4 asin(|q1 - q2| / 2) with the closer sign. Unlike
    the arccos of a dot product, it stays exact near zero. With ``subset``, the second model
    can drop images of the first, and only the images that it keeps are compared.
    """
    a, b = read_fixed_poses(first), read_fixed_poses(second)
    if not set(b) <= set(a) or (not subset and set(a) != set(b)):
        raise ValueError("the models register different images")
    angle = shift = 0.0
    for image, other in b.items():
        pose = a[image]
        sign = 1.0 if sum(x * y for x, y in zip(pose[0], other[0])) >= 0 else -1.0
        chord = math.sqrt(sum((x - sign * y) ** 2 for x, y in zip(pose[0], other[0])))
        angle = max(angle, math.degrees(4 * math.asin(min(chord / 2, 1.0))))
        shift = max(shift, math.dist(_center(pose), _center(other)))
    return {"images": len(b), "max_rotation_deg": angle, "max_center_shift": shift}


def main(argv: Sequence[str] | None = None) -> int:
    """Print FIXED_POSE_CHECK and return 1 when the rebuild moved a pose or a camera."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input_model", type=Path)
    parser.add_argument("rebuilt_model", type=Path)
    parser.add_argument("--max-rotation-deg", type=float, default=1e-6)
    parser.add_argument("--max-center-shift", type=float, default=1e-6)
    args = parser.parse_args(argv)
    change = pose_change(args.input_model, args.rebuilt_model)
    holds = []
    if change["max_rotation_deg"] > args.max_rotation_deg:
        holds.append("rotation")
    if change["max_center_shift"] > args.max_center_shift:
        holds.append("center")
    for name in FIXED_FILES:
        source, rebuilt = args.input_model / name, args.rebuilt_model / name
        if source.exists() and (
            not rebuilt.exists() or source.read_bytes() != rebuilt.read_bytes()
        ):
            holds.append("changed:" + name)
    report = {**change, "status": "blocked" if holds else "passed", "holds": holds}
    print("FIXED_POSE_CHECK", json.dumps(report), flush=True)
    return 1 if holds else 0


if __name__ == "__main__":
    sys.exit(main())
