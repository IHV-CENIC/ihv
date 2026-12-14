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
