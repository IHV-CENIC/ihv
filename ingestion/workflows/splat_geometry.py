"""Independently reproject every supported native COLMAP observation."""

from __future__ import annotations
import argparse
import array
import ctypes
import hashlib
import json
import math
import os
import struct
import tempfile
import time
from pathlib import Path

INVALID = (1 << 64) - 1


def read(handle, fmt):
    """Read one exact little-endian binary record or reject truncation."""
    size = struct.calcsize("<" + fmt)
    data = handle.read(size)
    if len(data) != size:
        raise ValueError("Truncated native model")
    return struct.unpack("<" + fmt, data)


def name_bytes(handle):
    """Read a bounded NUL-terminated native image name."""
    result = bytearray()
    while True:
        byte = handle.read(1)
        if not byte:
            raise ValueError("Truncated image name")
        if byte == b"\0":
            return bytes(result)
        result.extend(byte)
        if len(result) > 65536:
            raise ValueError("Unbounded image name")


def rotation(q):
    """Validate a unit quaternion and return its row-major rotation matrix."""
    norm = math.sqrt(sum(v * v for v in q))
    if not math.isfinite(norm) or abs(norm - 1) > 1e-5:
        raise ValueError("Invalid quaternion")
    w, x, y, z = (v / norm for v in q)
    return (
        1 - 2 * y * y - 2 * z * z,
        2 * x * y - 2 * w * z,
        2 * x * z + 2 * w * y,
        2 * x * y + 2 * w * z,
        1 - 2 * x * x - 2 * z * z,
        2 * y * z - 2 * w * x,
        2 * x * z - 2 * w * y,
        2 * y * z + 2 * w * x,
        1 - 2 * x * x - 2 * y * y,
    )


def cameras(root):
    """Read supported camera layouts and retain their exact projection parameters."""
    result = {}
    with (root / "cameras.bin").open("rb") as f:
        for _ in range(read(f, "Q")[0]):
            ident, model, width, height = read(f, "iiQQ")
            counts = {0: 3, 1: 4, 2: 4, 4: 8}
            if model not in counts:
                raise ValueError("Unsupported camera model for independent projection")
            params = read(f, "d" * counts[model])
            assert ident not in result
            if model in (0, 2):
                params = (params[0], params[0], *params[1:])
            assert (
                width > 0
                and height > 0
                and params[0] > 0
                and params[1] > 0
                and all(math.isfinite(v) for v in params)
            )
            result[ident] = (width, height, *params)
        assert not f.read(1)
    return result


def _projection_kernel(path):
    """Load an explicitly selected CPU helper with the supported projection ABI."""
    data = Path(path).read_bytes()
    _check_projection_digest(hashlib.sha256(data).hexdigest())
    # A private verified copy prevents path replacement and stale dlopen handles.
    with tempfile.TemporaryDirectory(prefix="splat-projection-") as directory:
        local = Path(directory) / "projection.so"
        local.write_bytes(data)
        library = ctypes.CDLL(str(local))
    if library.splat_projection_abi() != 1:
        raise ValueError("Unsupported projection helper ABI")
    pointer = ctypes.POINTER(ctypes.c_double)
    project = library.splat_project
    project.argtypes = [
        ctypes.c_size_t,
        *([pointer] * 5),
        ctypes.c_size_t,
        pointer,
        pointer,
        ctypes.POINTER(ctypes.c_uint64),
    ]
    project.restype = ctypes.c_int
    return project


def _check_projection_digest(digest):
    expected = os.environ.get("SPLAT_PROJECTION_SHA256")
    if expected and digest != expected:
        raise ValueError("Projection helper differs from the qualified binary")


def projection_fingerprint():
    """Bind cache identity to the selected binary and enforce its qualified digest."""
    path = os.environ.get("SPLAT_PROJECTION_LIBRARY")
    if not path:
        return None
    data = Path(path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    _check_projection_digest(digest)
    return {"sha256": digest, "bytes": len(data)}


def _project_batch(kernel, xyz, uv, rotation, translation, camera, sse, depth):
    """Project valid observations while preserving the original global summation order."""
    inputs = [
        xyz,
        uv,
        array.array("d", rotation),
        array.array("d", translation),
        array.array("d", camera),
    ]
    pointers = [(ctypes.c_double * len(value)).from_buffer(value) for value in inputs]
    errors = array.array("d", [0]) * (len(uv) // 2)
    output = (ctypes.c_double * len(errors)).from_buffer(errors)
    total = ctypes.c_double(sse)
    negative = ctypes.c_uint64(depth)
    status = kernel(
        len(errors),
        *pointers,
        len(camera),
        output,
        ctypes.byref(total),
        ctypes.byref(negative),
    )
    if status:
        raise ValueError(
            {1: "Observation projects at zero depth", 2: "Nonfinite residual"}.get(
                status, "Unsupported projection parameters"
            )
        )
    return errors, total.value, negative.value


def audit(root, *, projection_library=None):
    """Check every native track and projection, optionally compiling only the arithmetic.

    The library can also be selected with SPLAT_PROJECTION_LIBRARY. Association checks,
    hashes and percentiles retain their scalar behavior. Inputs must remain immutable.
    """
    if not __debug__:
        raise ValueError("Geometry validation requires enabled assertion checks")
    root = Path(root)
    projection_library = projection_library or os.environ.get("SPLAT_PROJECTION_LIBRARY")
    kernel = _projection_kernel(projection_library) if projection_library else None
    start = time.monotonic()
    calib = cameras(root)
    xyz = {}
    tracks = {}
    point_digests = {}
    track_count = 0
    with (root / "points3D.bin").open("rb") as f:
        for _ in range(read(f, "Q")[0]):
            row = read(f, "QdddBBBd")
            ident = row[0]
            count = read(f, "Q")[0]
            raw = f.read(8 * count)
            assert len(raw) == 8 * count
            assert ident not in xyz and all(math.isfinite(v) for v in row[1:4])
            xyz[ident] = row[1:4]
            tracks[ident] = set(struct.iter_unpack("<II", raw))
            assert len(tracks[ident]) == count
            track_count += count
            point_digests[ident] = hashlib.sha256(
                struct.pack("<QBBBQ", ident, *row[4:7], count)
                + b"".join(struct.pack("<II", *v) for v in sorted(tracks[ident]))
            ).digest()
        assert not f.read(1)
    structure = hashlib.sha256()
    for ident in sorted(point_digests):
        structure.update(point_digests[ident])
    errors = array.array("d")
    depth_bad = 0
    invalid_rows = 0
    rows = 0
    centers = {}
    poses = {}
    image_hashes = {}
    seen = set()
    sse = 0.0
    with (root / "images.bin").open("rb") as f:
        for _ in range(read(f, "Q")[0]):
            row = read(f, "IdddddddI")
            ident = row[0]
            q = row[1:5]
            t = row[5:8]
            camera = row[8]
            name = name_bytes(f)
            count = read(f, "Q")[0]
            assert ident not in seen
            seen.add(ident)
            r = rotation(q)
            width, height, fx, fy, cx, cy = calib[camera][:6]
            distortion = calib[camera][6:]
            raw = f.read(24 * count)
            assert len(raw) == 24 * count
            image_hashes[ident] = hashlib.sha256(
                struct.pack("<IIQ", ident, camera, count) + name + b"\0" + raw
            ).digest()
            rows += count
            decoded = name.decode("utf-8")
            centers[decoded] = [-sum(r[3 * j + i] * t[j] for j in range(3)) for i in range(3)]
            poses[decoded] = {"rotation": list(r), "translation": list(t)}
            batch_xyz = array.array("d")
            batch_uv = array.array("d")
            for index, (u, v, point) in enumerate(struct.iter_unpack("<ddQ", raw)):
                if point == INVALID:
                    invalid_rows += 1
                    continue
                assert point in xyz and (ident, index) in tracks[point], (
                    "Track and image observation disagree"
                )
                tracks[point].remove((ident, index))
                x, y, z = xyz[point]
                if kernel is not None:
                    batch_xyz.extend((x, y, z))
                    batch_uv.extend((u, v))
                    continue
                px = r[0] * x + r[1] * y + r[2] * z + t[0]
                py = r[3] * x + r[4] * y + r[5] * z + t[1]
                pz = r[6] * x + r[7] * y + r[8] * z + t[2]
                if pz <= 0:
                    depth_bad += 1
                if abs(pz) < 1e-12:
                    raise ValueError("Observation projects at zero depth")
                nx, ny = px / pz, py / pz
                if distortion:
                    radius = nx * nx + ny * ny
                    if len(distortion) == 1:
                        factor = 1 + distortion[0] * radius
                        nx, ny = nx * factor, ny * factor
                    else:
                        k1, k2, p1, p2 = distortion
                        factor = 1 + k1 * radius + k2 * radius * radius
                        nx, ny = (
                            nx * factor + 2 * p1 * nx * ny + p2 * (radius + 2 * nx * nx),
                            ny * factor + p1 * (radius + 2 * ny * ny) + 2 * p2 * nx * ny,
                        )
                squared = (fx * nx + cx - u) ** 2 + (fy * ny + cy - v) ** 2
                if not math.isfinite(squared):
                    raise ValueError("Nonfinite residual")
                sse += squared
                errors.append(math.sqrt(squared))
            if kernel is not None and batch_uv:
                batch_errors, sse, depth_bad = _project_batch(
                    kernel, batch_xyz, batch_uv, r, t, calib[camera][2:], sse, depth_bad
                )
                errors.extend(batch_errors)
        assert not f.read(1)
    assert len(errors) == track_count and all(not value for value in tracks.values()), (
        "Unmatched track references"
    )
    observations = hashlib.sha256()
    for ident in sorted(image_hashes):
        observations.update(image_hashes[ident])
    ordered = sorted(errors)
    assert ordered

    def percentile(p):
        return ordered[round((len(ordered) - 1) * p)]

    return {
        "status": "all_native_tracks_reprojected",
        "registered_images": len(seen),
        "points": len(xyz),
        "observations": len(errors),
        "feature_rows": rows,
        "untriangulated_rows": invalid_rows,
        "negative_depth_observations": depth_bad,
        "radial_pixel_rms": math.sqrt(sse / len(errors)),
        "radial_pixel_median": percentile(0.5),
        "radial_pixel_p95": percentile(0.95),
        "radial_pixel_p99": percentile(0.99),
        "radial_pixel_max": ordered[-1],
        "squared_pixel_sum": sse,
        "track_structure_sha256": structure.hexdigest(),
        "image_observations_sha256": observations.hexdigest(),
        "cameras": {str(k): list(v) for k, v in calib.items()},
        "camera_centers": centers,
        "camera_poses": poses,
        "seconds": time.monotonic() - start,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("model", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    result = audit(a.model)
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in ["camera_centers", "camera_poses", "cameras"]
            },
            indent=2,
        ),
        flush=True,
    )
