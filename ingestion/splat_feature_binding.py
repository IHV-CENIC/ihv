"""Bind every native feature row to its immutable COLMAP database on CPU scratch.

This checks raw pixel identity, including untriangulated rows. It does not replace
geometry, source-coverage or trajectory checks. Only the Python standard library is used.
"""

from __future__ import annotations

import array
import hashlib
import math
from pathlib import Path
import sqlite3
import struct
import sys
from typing import Any, BinaryIO

_PARAMETER_COUNTS = {0: 3, 1: 4, 2: 4, 4: 8}
_CHUNK_ROWS = 65536


def _array(data: bytes, kind: str) -> array.array:
    values = array.array(kind)
    values.frombytes(data)
    if sys.byteorder != "little":
        values.byteswap()
    return values


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _read(handle: BinaryIO, fmt: str) -> tuple[Any, ...]:
    size = struct.calcsize("<" + fmt)
    data = handle.read(size)
    _require(len(data) == size, "Truncated native model")
    return struct.unpack("<" + fmt, data)


def _name(handle: BinaryIO) -> bytes:
    name = bytearray()
    while True:
        byte = handle.read(1)
        _require(bool(byte), "Truncated image name")
        if byte == b"\0":
            return bytes(name)
        name.extend(byte)
        _require(len(name) <= 65536, "Unbounded image name")


def verify_raw_database(model: Path | str, database: Path | str) -> dict[str, Any]:
    """Check every feature in bounded chunks and retain the existing exact proof format.

    Inputs must be stable, checkpointed files without pending SQLite journals. The
    caller binds file hashes before staging. Calibration values can differ because
    the model retains refined intrinsics. Camera model and dimensions must match.
    Raise ValueError for malformed records or any feature-identity mismatch.
    """
    model = Path(model)
    proof = hashlib.sha256()
    count = 0
    seen: set[int] = set()
    active_cameras: set[int] = set()
    db = sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        cameras = {}
        with (model / "cameras.bin").open("rb") as stream:
            for _ in range(_read(stream, "Q")[0]):
                ident, native_model, width, height = _read(stream, "iiQQ")
                _require(native_model in _PARAMETER_COUNTS, "Unsupported native camera model")
                _require(ident not in cameras, "Duplicate native camera")
                _read(stream, "d" * _PARAMETER_COUNTS[native_model])
                cameras[ident] = native_model, width, height
            _require(not stream.read(1), "Trailing native camera data")
        with (model / "images.bin").open("rb") as stream:
            for _ in range(_read(stream, "Q")[0]):
                row = _read(stream, "IdddddddI")
                ident, camera = row[0], row[8]
                name = _name(stream)
                _require(ident not in seen, "Duplicate native image")
                seen.add(ident)
                active_cameras.add(camera)
                _require(
                    db.execute(
                        "SELECT name,camera_id FROM images WHERE image_id=?", (ident,)
                    ).fetchone()
                    == (name.decode(), camera),
                    "Image identity differs from database",
                )
                _require(
                    camera in cameras
                    and db.execute(
                        "SELECT model,width,height FROM cameras WHERE camera_id=?", (camera,)
                    ).fetchone()
                    == cameras[camera],
                    "Camera model or dimensions differ",
                )
                features = db.execute(
                    "SELECT rows,cols,data FROM keypoints WHERE image_id=?", (ident,)
                ).fetchone()
                _require(features is not None, "Missing database features")
                rows, cols, blob = features
                n = _read(stream, "Q")[0]
                _require(
                    rows == n
                    and cols in (2, 4, 6)
                    and isinstance(blob, bytes)
                    and len(blob) == rows * cols * 4,
                    "Feature layout differs",
                )
                proof.update(struct.pack("<IIQ", ident, camera, n) + name + b"\0")
                for offset in range(0, n, _CHUNK_ROWS):
                    size = min(_CHUNK_ROWS, n - offset)
                    raw = stream.read(size * 24)
                    _require(len(raw) == size * 24, "Truncated features")
                    xy = _array(raw, "d")
                    del xy[2::3]
                    features = _array(
                        blob[offset * cols * 4 : (offset + size) * cols * 4], "f"
                    )
                    if cols != 2:
                        selected = array.array("f", [0.0]) * (size * 2)
                        selected[::2] = features[::cols]
                        selected[1::2] = features[1::cols]
                        features = selected
                    _require(
                        all(map(math.isfinite, xy)) and xy == features,
                        "Raw feature coordinates differ",
                    )
                    # Preserve little-endian x,y bytes in image/feature order. Point IDs
                    # belong to geometry validation and are excluded from this proof.
                    if sys.byteorder != "little":
                        xy.byteswap()
                    proof.update(xy)
                count += n
            _require(not stream.read(1), "Trailing native image data")
    finally:
        db.close()
    return {
        "status": "all_raw_feature_rows_exactly_bound_to_database",
        "registered_images": len(seen),
        "active_camera_ids": sorted(active_cameras),
        "point2D_rows": count,
        "identity_xy_sha256": proof.hexdigest(),
        "scope": (
            "Database calibration may be an initial estimate; "
            "resumed model retains its refined raw calibration."
        ),
    }
