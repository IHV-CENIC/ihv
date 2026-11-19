"""Read the existing shared COLMAP frame for spatial patch planning."""

from __future__ import annotations
from pathlib import Path
import numpy as np
from ingestion.workflows.splat_geometry import read, name_bytes, rotation


def image_poses(model: Path) -> dict[int, dict]:
    """Read solved source poses without remapping or running bundle adjustment."""
    result = {}
    with (model / "images.bin").open("rb") as f:
        for _ in range(read(f, "Q")[0]):
            row = read(f, "IdddddddI")
            name = name_bytes(f).decode()
            r = np.asarray(rotation(row[1:5])).reshape(3, 3)
            t = np.asarray(row[5:8])
            count = read(f, "Q")[0]
            f.seek(count * 24, 1)
            result[row[0]] = {
                "image": name,
                "center": (-r.T @ t).tolist(),
                "rotation": r.tolist(),
                "camera_id": row[8],
            }
        if f.read(1):
            raise ValueError("Extra image-model bytes")
    return result


def point_tracks(model: Path):
    """Stream native point coordinates and source image IDs with bounded memory."""
    with (model / "points3D.bin").open("rb") as f:
        for _ in range(read(f, "Q")[0]):
            row = read(f, "QdddBBBd")
            count = read(f, "Q")[0]
            raw = f.read(8 * count)
            if len(raw) != 8 * count:
                raise ValueError("Truncated point track")
            yield np.asarray(row[1:4]), np.frombuffer(raw, dtype="<u4").reshape(-1, 2)[:, 0]
        if f.read(1):
            raise ValueError("Extra point-model bytes")


def metric_frame(poses: dict, frames: list[dict]) -> dict:
    """Fit one capture-wide positive similarity to GPS XY; this does not establish AGL."""
    inventory = {f["image"]: f for f in frames}
    ids = sorted(poses)
    centers = np.asarray([poses[i]["center"] for i in ids])
    gps = np.asarray([inventory[poses[i]["image"]]["gps"] for i in ids])
    origin = gps.mean(axis=0)
    east = np.radians(gps[:, 0] - origin[0]) * 6371008.8 * np.cos(np.radians(origin[1]))
    north = np.radians(gps[:, 1] - origin[1]) * 6371008.8
    target = np.column_stack([east, north, np.zeros(len(gps))])
    x = centers - centers.mean(0)
    u, values, vt = np.linalg.svd(x.T @ (target - target.mean(0)))
    d = np.ones(3)
    d[-1] = np.linalg.det(u @ vt)
    r = u @ np.diag(d) @ vt
    s = float(sum(values * d) / sum((x * x).flat))
    matrix = np.eye(4)
    matrix[:3, :3] = s * r.T
    matrix[:3, 3] = -matrix[:3, :3] @ centers.mean(0)
    if not np.isfinite(matrix).all() or s <= 0:
        raise ValueError("Source camera trajectory cannot define a metric frame")
    fitted = centers @ matrix[:3, :3].T + matrix[:3, 3]
    return {
        "source_to_world": matrix.tolist(),
        "gps_origin_lon_lat": origin.tolist(),
        "gps_xy_rms_m": float(
            np.sqrt(np.mean(np.sum((fitted[:, :2] - target[:, :2]) ** 2, axis=1)))
        ),
        "height_reference": "local SfM frame; not AGL",
        "camera_bounds_xy": [
            float(fitted[:, 0].min()),
            float(fitted[:, 1].min()),
            float(fitted[:, 0].max()),
            float(fitted[:, 1].max()),
        ],
    }
