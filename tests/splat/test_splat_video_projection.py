"""Check calibrated panorama projections through real FFmpeg image processing."""

import math
import shutil

from PIL import Image
import pytest

from ingestion.workflows.splat_video_projection import prepare_equirectangular_views


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required")
def test_projection_preserves_frame_groups_and_pinhole_geometry(tmp_path):
    """Map each panorama to rig views whose pixels match the declared yaw and pinhole model."""
    panoramas = tmp_path / "panoramas"
    panoramas.mkdir()
    # Equirectangular longitude is a red ramp; latitude is a green ramp.
    image = Image.new("RGB", (512, 256))
    image.putdata([(x // 2, y, 80) for y in range(256) for x in range(512)])
    for index in (0, 60):
        image.save(panoramas / f"{index}.jpg", quality=100)
    result = prepare_equirectangular_views(
        panoramas,
        tmp_path / "projected",
        frame_indices=[0, 60],
        image_size=128,
        fov_degrees=90,
        pitch_degrees=0,
        yaws=[0, 90, 180, 270],
    )
    assert len(result["frames"]) == 8
    assert [c["yaw_degrees"] for c in result["cameras"]] == [0, 90, -180, -90]
    rig = result["colmap_rig"]["cameras"]
    assert rig[0]["ref_sensor"] is True
    assert rig[1]["cam_from_rig_rotation"] == pytest.approx(
        [math.sqrt(0.5), 0, -math.sqrt(0.5), 0]
    )
    assert rig[1]["cam_from_rig_translation"] == [0, 0, 0]
    assert {r["source_frame_index"] for r in result["frames"]} == {0, 60}
    camera = result["cameras"][0]
    assert camera["model"] == "PINHOLE"
    assert camera["params"] == pytest.approx([64, 64, 64, 64])
    path = tmp_path / "projected" / result["frames"][0]["image_path"]
    with Image.open(path) as output:
        assert output.size == (128, 128)
        for x in (32, 64, 96):
            expected = 128 + math.degrees(math.atan((x - 64) / 64)) * 256 / 360
            assert output.getpixel((x, 64))[0] == pytest.approx(expected, abs=3)
    # A positive FFmpeg yaw turns toward increasing panorama longitude.
    with Image.open(tmp_path / "projected/images/view-01/frame_000001.jpg") as output:
        assert output.getpixel((64, 64))[0] == pytest.approx(192, abs=3)
    with Image.open(tmp_path / "projected/images/view-03/frame_000001.jpg") as output:
        assert output.getpixel((64, 64))[0] == pytest.approx(64, abs=3)


def test_projection_rejects_missing_frames_before_creating_output(tmp_path):
    """Reject a missing panorama frame before creating the output directory."""
    with pytest.raises(ValueError, match="panorama"):
        prepare_equirectangular_views(tmp_path, tmp_path / "out", frame_indices=[0])
    assert not (tmp_path / "out").exists()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required")
def test_tilted_rig_matches_native_projected_rays(tmp_path):
    """Make the rig rotation of a pitched view match the ray that FFmpeg projects."""
    panoramas = tmp_path / "panoramas"
    panoramas.mkdir()
    image = Image.new("RGB", (512, 256))
    image.putdata([(x // 2, y, 80) for y in range(256) for x in range(512)])
    image.save(panoramas / "0.jpg", quality=100)
    result = prepare_equirectangular_views(
        panoramas,
        tmp_path / "projected",
        frame_indices=[0],
        image_size=128,
        fov_degrees=90,
        pitch_degrees=-20,
        yaws=[0, 90],
    )
    w, x, y, z = result["colmap_rig"]["cameras"][1]["cam_from_rig_rotation"]
    # Inverse quaternion rotates this camera's optical axis into reference view 0.
    rx, ry, rz = 2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)
    pitch = math.radians(-20)
    py, pz = (
        math.cos(pitch) * ry - math.sin(pitch) * rz,
        math.sin(pitch) * ry + math.cos(pitch) * rz,
    )
    longitude = math.atan2(rx, pz)
    latitude = math.atan2(py, math.hypot(rx, pz))
    with Image.open(tmp_path / "projected/images/view-01/frame_000001.jpg") as output:
        red, green, _ = output.getpixel((64, 64))
        assert red == pytest.approx(128 + longitude * 128 / math.pi, abs=3)
        assert green == pytest.approx(128 + latitude * 256 / math.pi, abs=3)
