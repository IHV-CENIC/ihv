"""Prepare bounded native training geometry and masks from independent feature tracks."""

from __future__ import annotations

from collections import Counter
import hashlib
from importlib import import_module
import itertools
import json
import math
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zlib

if __package__:
    from ingestion.workflows import splat_geometry as geometry
else:
    geometry = import_module("splat_geometry")


class InsufficientImageSupport(ValueError):
    """Identify views that must be replaced before training admission."""

    def __init__(
        self, image_name: str, points: int, *, insufficient_views: dict[str, int] | None = None
    ):
        self.image_name = image_name
        self.points = points
        self.insufficient_views = (
            {image_name: points} if insufficient_views is None else insufficient_views
        )
        super().__init__(f"Insufficient image support for {image_name}: {points}")


def _hull(points):
    points = sorted(set(points))

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    parts = []
    for sequence in (points, reversed(points)):
        part = []
        for point in sequence:
            while len(part) >= 2 and cross(part[-2], part[-1], point) <= 0:
                part.pop()
            part.append(point)
        parts.extend(part[:-1])
    return parts


def _mask(points, width, height, margin):
    polygon = _hull(
        (x + dx, y + dy)
        for x, y in points
        for dx in (-margin, margin)
        for dy in (-margin, margin)
    )
    if len(polygon) < 3:
        raise ValueError("Insufficient image support for a mask polygon")
    rows = []
    covered = 0
    for row in range(height):
        y = row + 0.5
        xs = []
        for a, b in zip(polygon, polygon[1:] + polygon[:1]):
            if min(a[1], b[1]) <= y < max(a[1], b[1]):
                xs.append(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
        left = max(0, min(width, math.floor(min(xs)))) if xs else 0
        right = max(left, min(width, math.ceil(max(xs)))) if xs else 0
        rows.append(b"\0" + b"\0" * left + b"\xff" * (right - left) + b"\0" * (width - right))
        covered += right - left
    if not covered:
        raise ValueError("Insufficient image support inside image bounds")

    def chunk(kind, payload):
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload))
        )

    data = b"\x89PNG\r\n\x1a\n" + chunk(
        b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    )
    data += chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")
    return data, covered


def _angle(point, observations):
    rays = []
    for center, capture_id in observations:
        ray = [p - c for p, c in zip(point, center)]
        norm = math.sqrt(sum(v * v for v in ray))
        if norm == 0:
            return 0
        rays.append(([v / norm for v in ray], capture_id))
    minimum_cosine = min(
        (
            sum(a * b for a, b in zip(u, v))
            for (u, first), (v, second) in itertools.combinations(rays, 2)
            if first != second
        ),
        default=1,
    )
    return math.degrees(math.acos(max(-1, min(1, minimum_cosine))))


def prepare_training_subset(
    source: Path,
    destination: Path,
    *,
    image_splits: dict[str, str],
    source_to_world: list[list[float]],
    context_bounds: list[float],
    image_capture_ids: dict[str, str] | None = None,
    minimum_training_views: int = 3,
    minimum_triangulation_degrees: float = 2,
    minimum_image_points: int = 50,
    mask_margin: int = 8,
) -> dict:
    """Publish a native derivative with scoped seeds, training support and pixel masks.

    Source images must already be selected through native image deletion. Geometry
    remains in the original coordinate frame. There is no height or terrain cut.
    Masks bound photometric loss to the convex support of retained context points.
    When capture IDs are supplied, apply the support minimum to distinct physical
    captures and measure triangulation only between those captures.
    """
    source, destination = Path(source), Path(destination)
    if destination.exists() or source.resolve() == destination.resolve():
        raise FileExistsError(destination)
    matrix = source_to_world
    if (
        len(matrix) != 4
        or any(len(row) != 4 for row in matrix)
        or not all(math.isfinite(v) for row in matrix for v in row)
        or list(matrix[3]) != [0, 0, 0, 1]
        or len(context_bounds) != 4
        or not all(math.isfinite(v) for v in context_bounds)
        or context_bounds[0] >= context_bounds[2]
        or context_bounds[1] >= context_bounds[3]
        or minimum_training_views < 2
        or int(minimum_training_views) != minimum_training_views
        or not 0 < minimum_triangulation_degrees <= 180
        or minimum_image_points < 3
        or mask_margin < 0
        or any(v not in {"train", "eval"} for v in image_splits.values())
    ):
        raise ValueError("Invalid training geometry policy")
    if image_capture_ids is not None:
        if set(image_capture_ids) != set(image_splits) or any(
            not isinstance(value, str) or not value for value in image_capture_ids.values()
        ):
            raise ValueError("Capture IDs must identify every selected image")
        split_by_capture: dict[str, str] = {}
        for name, capture_id in image_capture_ids.items():
            split = image_splits[name]
            if split_by_capture.setdefault(capture_id, split) != split:
                raise ValueError(
                    "A physical capture cannot span training and evaluation splits"
                )
    columns = [[matrix[i][j] for i in range(3)] for j in range(3)]
    scale2 = sum(v * v for v in columns[0])
    det = (
        matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
        - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
        + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0])
    )
    if (
        scale2 <= 0
        or det <= 0
        or any(
            not math.isclose(
                sum(a * b for a, b in zip(u, v)),
                scale2 if i == j else 0,
                rel_tol=1e-7,
                abs_tol=scale2 * 1e-7,
            )
            for i, u in enumerate(columns)
            for j, v in enumerate(columns)
        )
    ):
        raise ValueError("Context frame must be a positive uniform similarity")
    calib = geometry.cameras(source)
    images = {}
    training_captures = {}
    with (source / "images.bin").open("rb") as stream:
        for _ in range(geometry.read(stream, "Q")[0]):
            row = geometry.read(stream, "IdddddddI")
            name = geometry.name_bytes(stream)
            count = geometry.read(stream, "Q")[0]
            raw = stream.read(count * 24)
            decoded_name = name.decode()
            if len(raw) != count * 24 or decoded_name not in image_splits:
                raise ValueError("Truncated or unexpected native image")
            r, t = geometry.rotation(row[1:5]), row[5:8]
            center = [-sum(r[j * 3 + i] * t[j] for j in range(3)) for i in range(3)]
            if row[0] in images:
                raise ValueError("Duplicate native image")
            images[row[0]] = {"header": row, "name": name, "raw": raw, "center": center}
            if image_splits[decoded_name] == "train":
                training_captures[row[0]] = (
                    row[0] if image_capture_ids is None else image_capture_ids[decoded_name]
                )
        if stream.read(1) or {v["name"].decode() for v in images.values()} != set(
            image_splits
        ):
            raise ValueError("Unexpected native image membership")
    retained = {}
    rejected: Counter[str] = Counter()
    angles = []
    supports = []
    capture_supports = []
    image_support: Counter[int] = Counter()
    count = 0
    with (source / "points3D.bin").open("rb") as stream:
        for _ in range(geometry.read(stream, "Q")[0]):
            row = geometry.read(stream, "QdddBBBdQ")
            raw = stream.read(row[-1] * 8)
            if len(raw) != row[-1] * 8:
                raise ValueError("Truncated point track")
            count += 1
            point = row[1:4]
            xy = [
                sum(matrix[i][j] * point[j] for j in range(3)) + matrix[i][3] for i in range(2)
            ]
            track = list(struct.iter_unpack("<II", raw))
            ids = [v[0] for v in track]
            if any(i not in images for i in ids):
                raise ValueError("Point refers to an unselected image")
            training = [i for i in ids if i in training_captures]
            capture_count = len({training_captures[i] for i in training})
            reason = None
            if (
                not context_bounds[0] <= xy[0] <= context_bounds[2]
                or not context_bounds[1] <= xy[1] <= context_bounds[3]
            ):
                reason = "outside_context"
            elif len(set(ids)) != len(ids):
                reason = "duplicate_image_observations"
            elif capture_count < minimum_training_views:
                reason = (
                    "insufficient_training_views"
                    if image_capture_ids is None
                    else "insufficient_training_captures"
                )
            else:
                angle = _angle(
                    point,
                    [(images[i]["center"], training_captures[i]) for i in sorted(training)],
                )
                if angle < minimum_triangulation_degrees:
                    reason = "insufficient_triangulation_angle"
            if reason:
                rejected[reason] += 1
            else:
                if row[0] in retained:
                    raise ValueError("Duplicate native point ID")
                retained[row[0]] = struct.pack("<QdddBBBdQ", *row) + raw
                image_support.update(ids)
                supports.append(len(training))
                capture_supports.append(capture_count)
                angles.append(angle)
        if stream.read(1) or not retained:
            raise ValueError("Invalid or empty scoped point model")
    insufficient = {
        image["name"].decode(): image_support[image_id]
        for image_id, image in images.items()
        if image_support[image_id] < minimum_image_points
    }
    if insufficient:
        first = next(iter(insufficient))
        raise InsufficientImageSupport(
            first, insufficient[first], insufficient_views=insufficient
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".splat-subset-", dir=destination.parent
    ) as temporary:
        target = Path(temporary) / "model"
        target.mkdir()
        for filename in ("cameras.bin", "rigs.bin", "frames.bin"):
            if (source / filename).is_file():
                shutil.copy2(source / filename, target / filename)
        with (target / "points3D.bin").open("wb") as stream:
            stream.write(struct.pack("<Q", len(retained)))
            for data in retained.values():
                stream.write(data)
        masks = {}
        mask_paths = set()
        with (target / "images.bin").open("wb") as stream:
            stream.write(struct.pack("<Q", len(images)))
            for ident, image in images.items():
                name = image["name"].decode()
                image_bytes = bytearray(image["raw"])
                uv = []
                for index, (x, y, point) in enumerate(struct.iter_unpack("<ddQ", image_bytes)):
                    if point in retained:
                        uv.append((x, y))
                    else:
                        struct.pack_into("<Q", image_bytes, index * 24 + 16, geometry.INVALID)
                if len(uv) < minimum_image_points:
                    raise InsufficientImageSupport(name, len(uv))
                path = Path("masks") / Path(name).with_suffix(".png")
                if path.is_absolute() or ".." in path.parts or str(path) in mask_paths:
                    raise ValueError("Invalid or colliding mask paths")
                mask_paths.add(str(path))
                width, height = calib[image["header"][8]][:2]
                data, covered = _mask(uv, width, height, mask_margin)
                (target / path).parent.mkdir(parents=True, exist_ok=True)
                (target / path).write_bytes(data)
                masks[name] = {
                    "file": str(path),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "source_feature_points": len(uv),
                    "pixels": covered,
                    "fraction": covered / (width * height),
                    "width": width,
                    "height": height,
                }
                stream.write(struct.pack("<IdddddddI", *image["header"]))
                stream.write(
                    image["name"]
                    + b"\0"
                    + struct.pack("<Q", len(image_bytes) // 24)
                    + image_bytes
                )
        report = {
            "status": "scoped_training_geometry_prepared",
            "input_points": count,
            "retained_points": len(retained),
            "rejected_points": dict(rejected),
            "minimum_retained_training_views": min(supports),
            "minimum_retained_triangulation_degrees": min(angles),
            "context_bounds": context_bounds,
            "source_to_world": source_to_world,
            "height_filter": False,
            "mask_policy": "convex_retained_feature_support",
            "mask_margin": mask_margin,
            "masks": masks,
        }
        if image_capture_ids is not None:
            report["minimum_retained_training_captures"] = min(capture_supports)
        (target / "training-geometry.json").write_text(json.dumps(report, indent=2) + "\n")
        os.replace(target, destination)
    return report
