"""Verify source camera poses at the native model interface used by patch planning."""

import math
import struct

import pytest

from ingestion.workflows.splat_colmap_inputs import image_poses


def test_native_pose_reader_preserves_rotation_and_camera_center(tmp_path):
    """Read each native pose with its image name, rotation, and camera center -R^T t."""
    # A 90-degree Z rotation and t=(2,3,4) imply C=-R^T t=(-3,2,-4).
    (tmp_path / "images.bin").write_bytes(
        struct.pack("<QIdddddddI", 1, 7, math.sqrt(0.5), 0, 0, math.sqrt(0.5), 2, 3, 4, 1)
        + b"drone/train_7.jpg\0"
        + struct.pack("<Q", 0)
    )
    poses = image_poses(tmp_path)
    assert poses[7]["image"] == "drone/train_7.jpg"
    assert poses[7]["center"] == pytest.approx([-3, 2, -4])
    assert poses[7]["rotation"][0] == pytest.approx([0, -1, 0], abs=1e-14)
