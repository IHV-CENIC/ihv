"""Write small synthetic COLMAP binary models and match databases for Splat stage tests."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from contextlib import closing
from pathlib import Path
import sqlite3
import struct

import numpy as np

PAIR_BASE = 2147483647


def quaternion(r: np.ndarray) -> tuple[float, float, float, float]:
    """Return (w, x, y, z) for a rotation matrix by the largest-component method."""
    if np.trace(r) > 0:
        s = 2 * np.sqrt(1 + np.trace(r))
        return s / 4, (r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s
    i = int(np.argmax(np.diag(r)))
    j, k = (i + 1) % 3, (i + 2) % 3
    s = 2 * np.sqrt(1 + r[i, i] - r[j, j] - r[k, k])
    q = [0.0] * 4
    q[0] = (r[k, j] - r[j, k]) / s
    q[1 + i], q[1 + j], q[1 + k] = s / 4, (r[i, j] + r[j, i]) / s, (r[i, k] + r[k, i]) / s
    return q[0], q[1], q[2], q[3]


def write_camera(root: Path, params: Sequence[float], *, size: int, model: int = 1) -> None:
    """Write cameras.bin with one camera (ID 1) of the given COLMAP model number."""
    (root / "cameras.bin").write_bytes(
        struct.pack(f"<QiiQQ{len(params)}d", 1, 1, model, size, size, *params)
    )


def write_images(
    root: Path,
    views: Iterable[tuple[str, np.ndarray, np.ndarray, np.ndarray, np.ndarray]],
) -> None:
    """Write images.bin from (name, R, t, pixels, point IDs) rows; IDs start at 1."""
    records = []
    for image_id, (image, r, t, pixels, points) in enumerate(views, 1):
        header = struct.pack("<IdddddddI", image_id, *quaternion(r), *t, 1)
        body = b"".join(
            struct.pack("<ddQ", u, v, int(point)) for (u, v), point in zip(pixels, points)
        )
        records.append(header + image.encode() + b"\0" + struct.pack("<Q", len(pixels)) + body)
    (root / "images.bin").write_bytes(struct.pack("<Q", len(records)) + b"".join(records))


def write_database(
    path: Path,
    images: Sequence[str],
    keypoints: Sequence[np.ndarray],
    descriptors: Sequence[np.ndarray],
    verified: dict[tuple[int, int], np.ndarray],
) -> None:
    """Write a COLMAP-shaped match database. Image IDs follow the order of ``images``."""
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(
            """
            CREATE TABLE images (image_id INTEGER PRIMARY KEY, name TEXT UNIQUE,
                                 camera_id INTEGER);
            CREATE TABLE keypoints (image_id INTEGER PRIMARY KEY, rows INTEGER, cols INTEGER,
                                    data BLOB);
            CREATE TABLE descriptors (image_id INTEGER PRIMARY KEY, rows INTEGER,
                                      cols INTEGER, data BLOB);
            CREATE TABLE two_view_geometries (pair_id INTEGER PRIMARY KEY, rows INTEGER,
                cols INTEGER, data BLOB, config INTEGER, F BLOB, E BLOB, H BLOB, qvec BLOB,
                tvec BLOB);
            """
        )
        for image_id, (image, points, values) in enumerate(
            zip(images, keypoints, descriptors), 1
        ):
            db.execute("INSERT INTO images VALUES (?, ?, 1)", (image_id, image))
            data = np.column_stack([points, np.ones(len(points)), np.zeros(len(points))])
            db.execute(
                "INSERT INTO keypoints VALUES (?, ?, 4, ?)",
                (image_id, len(points), data.astype(np.float32).tobytes()),
            )
            db.execute(
                "INSERT INTO descriptors VALUES (?, ?, 128, ?)",
                (image_id, len(values), values.astype(np.uint8).tobytes()),
            )
        for (first, second), matches in verified.items():
            db.execute(
                "INSERT INTO two_view_geometries (pair_id, rows, cols, data, config) "
                "VALUES (?, ?, 2, ?, 2)",
                (
                    PAIR_BASE * first + second,
                    len(matches),
                    np.ascontiguousarray(matches, np.uint32).tobytes(),
                ),
            )


def write_points(
    root: Path, points: Iterable[tuple[int, Sequence[float], float, Sequence[tuple[int, int]]]]
) -> None:
    """Write points3D.bin from (point ID, xyz, error, track of (image, index)) rows."""
    records = [
        struct.pack("<QdddBBBdQ", ident, *xyz, 70, 80, 90, error, len(track))
        + b"".join(struct.pack("<II", *element) for element in track)
        for ident, xyz, error, track in points
    ]
    (root / "points3D.bin").write_bytes(struct.pack("<Q", len(records)) + b"".join(records))


def _read_images(root: Path) -> dict[int, tuple[tuple, str, list[tuple[float, float, int]]]]:
    """Return {image ID: (header without the ID, name, observations)} from images.bin."""
    data = (root / "images.bin").read_bytes()
    images, offset = {}, 8
    for _ in range(struct.unpack_from("<Q", data)[0]):
        ident, *header = struct.unpack_from("<IdddddddI", data, offset)
        offset += struct.calcsize("<IdddddddI")
        end = data.index(b"\0", offset)
        name, offset = data[offset:end].decode(), end + 1
        (count,) = struct.unpack_from("<Q", data, offset)
        offset += 8
        observations = [
            struct.unpack_from("<ddQ", data, offset + 24 * i) for i in range(count)
        ]
        offset += 24 * count
        images[ident] = (tuple(header), name, observations)
    return images


def _read_points(root: Path) -> dict[int, tuple[tuple, tuple, float, list[tuple[int, int]]]]:
    """Return {point ID: (xyz, rgb, error, track)} from points3D.bin."""
    data = (root / "points3D.bin").read_bytes()
    points, offset = {}, 8
    for _ in range(struct.unpack_from("<Q", data)[0]):
        ident, x, y, z, r, g, b, error, length = struct.unpack_from("<QdddBBBdQ", data, offset)
        offset += struct.calcsize("<QdddBBBdQ")
        track = [struct.unpack_from("<II", data, offset + 8 * i) for i in range(length)]
        offset += 8 * length
        points[ident] = ((x, y, z), (r, g, b), error, track)
    return points


def colmap_stand_in(
    command: Sequence[str], *, check: bool, timeout: float | None = None
) -> None:
    """Run ``model_converter`` to text or ``image_deleter`` on a small binary model.

    Like COLMAP, the deleter keeps the IDs of the other images, removes the observations of the
    deleted images from each track, and deletes a point whose track falls below two views.
    """
    assert check and command[0] == "colmap"

    def option(name: str) -> Path:
        return Path(command[command.index(name) + 1])

    source, target = option("--input_path"), option("--output_path")
    images, points = _read_images(source), _read_points(source)
    if command[1] == "model_converter":
        assert command[-2:] == ["--output_type", "TXT"]
        params = struct.unpack_from("<QiiQQdddd", (source / "cameras.bin").read_bytes())
        (target / "cameras.txt").write_text(
            " ".join(map(str, (params[1], "PINHOLE", *params[3:]))) + "\n"
        )
        lines = []
        for ident, (header, name, observations) in images.items():
            lines.append(" ".join(map(str, (ident, *header, name))))
            lines.append(
                " ".join(f"{u} {v} {-1 if p == 2**64 - 1 else p}" for u, v, p in observations)
            )
        (target / "images.txt").write_text("\n".join(lines) + "\n")
        (target / "points3D.txt").write_text(
            "".join(
                " ".join(map(str, (ident, *xyz, *rgb, error, *[v for e in track for v in e])))
                + "\n"
                for ident, (xyz, rgb, error, track) in points.items()
            )
        )
        return
    assert command[1] == "image_deleter"
    dropped = set(option("--image_names_path").read_text().split())
    removed = {ident for ident, (_, name, _) in images.items() if name in dropped}
    kept_points = {}
    for ident, (xyz, rgb, error, track) in points.items():
        track = [element for element in track if element[0] not in removed]
        if len(track) >= 2:
            kept_points[ident] = (xyz, error, track)
    records = []
    for ident, (header, name, observations) in images.items():
        if ident in removed:
            continue
        body = b"".join(
            struct.pack("<ddQ", u, v, p if p in kept_points else 2**64 - 1)
            for u, v, p in observations
        )
        records.append(
            struct.pack("<IdddddddI", ident, *header)
            + name.encode()
            + b"\0"
            + struct.pack("<Q", len(observations))
            + body
        )
    (target / "images.bin").write_bytes(struct.pack("<Q", len(records)) + b"".join(records))
    write_points(target, ((i, xyz, e, t) for i, (xyz, e, t) in kept_points.items()))
    (target / "cameras.bin").write_bytes((source / "cameras.bin").read_bytes())
