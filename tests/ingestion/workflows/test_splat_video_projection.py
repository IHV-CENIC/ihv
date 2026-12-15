"""Check calibrated panorama projections through real FFmpeg image processing."""

import math
import shutil

from PIL import Image
import pytest

from ingestion.workflows.splat_holdout_audit import view_roles_from_names
from ingestion.workflows.splat_video_projection import (
    colmap_panorama_rig,
    held_out_captures,
    prepare_equirectangular_views,
)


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


def _matrix(axis: str, degrees: float) -> list[list[float]]:
    """Return a right-handed rotation matrix about the x or y axis."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    if axis == "x":
        return [[1, 0, 0], [0, c, -s], [0, s, c]]
    return [[c, 0, s], [0, 1, 0], [-s, 0, c]]


def _product(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    """Multiply two 3 by 3 matrices."""
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _quaternion_matrix(q: list[float]) -> list[list[float]]:
    """Convert a COLMAP [w, x, y, z] quaternion to its rotation matrix."""
    w, x, y, z = q
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ]


@pytest.mark.parametrize(
    ("yaws", "pitches"),
    [
        pytest.param([0, 90, 180, -90], [-20, -20, -20, -20], id="shared-pitch"),
        pytest.param([0, 45, 180, -45], [-20, 0, -20, -10], id="per-face-pitch"),
        pytest.param([30, 120], [10, -35], id="turned-reference"),
    ],
)
def test_rig_rotation_follows_each_face_yaw_and_pitch(yaws, pitches):
    """Give each sensor the rotation from the reference camera that FFmpeg projects.

    FFmpeg v360 uses camera_from_panorama = Rx(-pitch) Ry(-yaw), so the rig rotation of face
    i is Rx(-pitch_i) Ry(-yaw_i) Ry(yaw_0) Rx(pitch_0).
    """
    cameras = [
        {
            "folder": f"images/view-{i:02d}",
            "model": "PINHOLE",
            "params": [1, 1, 1, 1],
            "yaw_degrees": yaw,
            "pitch_degrees": pitch,
        }
        for i, (yaw, pitch) in enumerate(zip(yaws, pitches))
    ]
    rig = colmap_panorama_rig(cameras)["cameras"]
    reference_from_panorama = _product(_matrix("x", -pitches[0]), _matrix("y", -yaws[0]))
    panorama_from_reference = [list(row) for row in zip(*reference_from_panorama)]
    assert rig[0]["ref_sensor"] is True
    for i in range(1, len(yaws)):
        face_from_panorama = _product(_matrix("x", -pitches[i]), _matrix("y", -yaws[i]))
        expected = _product(face_from_panorama, panorama_from_reference)
        actual = _quaternion_matrix(rig[i]["cam_from_rig_rotation"])
        for row, expected_row in zip(actual, expected):
            assert row == pytest.approx(expected_row, abs=1e-12)
        assert rig[i]["cam_from_rig_translation"] == [0.0, 0.0, 0.0]


def test_held_out_captures_take_every_nth_capture_from_the_offset():
    """Hold out the B North capture positions: every tenth capture from the fourth."""
    captures = list(range(1000, 1063))
    assert held_out_captures(captures, every=10, offset=3) == [
        1003,
        1013,
        1023,
        1033,
        1043,
        1053,
    ]
    for every, offset in ((1, 0), (10, 10), (10, -1), (True, 0)):
        with pytest.raises(ValueError, match="held-out"):
            held_out_captures(captures, every=every, offset=offset)
    with pytest.raises(ValueError, match="training capture"):
        held_out_captures([1000], every=10)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required")
def test_projection_names_each_view_by_its_split_and_capture(tmp_path):
    """Name views so that the audit's default pattern reads one split for each capture."""
    panoramas = tmp_path / "panoramas"
    panoramas.mkdir()
    for index in (7, 15, 23):
        Image.new("RGB", (64, 32), (index, 0, 0)).save(panoramas / f"{index}.jpg")
    result = prepare_equirectangular_views(
        panoramas,
        tmp_path / "projected",
        frame_indices=[7, 15, 23],
        image_size=32,
        yaws=[0, 90],
        eval_captures=[15],
    )
    names = [row["image_path"].removeprefix("images/") for row in result["frames"]]
    roles = view_roles_from_names(names)
    assert {(r.direction, r.capture, r.split) for r in roles.values()} == {
        (view, capture, "eval" if capture == 15 else "train")
        for view in ("view-00", "view-01")
        for capture in (7, 15, 23)
    }
    assert [row["split"] for row in result["frames"][:3]] == ["train", "eval", "train"]
    assert result["evaluation_captures"] == [15]
    on_disk = sorted(p.name for p in (tmp_path / "projected/images/view-01").iterdir())
    assert on_disk == [
        "eval_capture_000015.jpg",
        "train_capture_000007.jpg",
        "train_capture_000023.jpg",
    ]


def test_projection_rejects_held_out_captures_outside_the_frames(tmp_path):
    """Require held-out captures among the projected frames before creating the output."""
    panoramas = tmp_path / "panoramas"
    panoramas.mkdir()
    for index in (0, 1):
        Image.new("RGB", (64, 32)).save(panoramas / f"{index}.jpg")
    with pytest.raises(ValueError, match="held-out"):
        prepare_equirectangular_views(
            panoramas, tmp_path / "out", frame_indices=[0, 1], eval_captures=[2]
        )
    assert not (tmp_path / "out").exists()


def test_projection_rejects_pitches_that_do_not_match_the_faces(tmp_path):
    """Require one pitch for each yaw, each within the FFmpeg range."""
    panoramas = tmp_path / "panoramas"
    panoramas.mkdir()
    Image.new("RGB", (64, 32)).save(panoramas / "0.jpg")
    for pitches in ([-20], [-20, 95], [-20, math.nan]):
        with pytest.raises(ValueError, match="pitch"):
            prepare_equirectangular_views(
                panoramas, tmp_path / "out", frame_indices=[0], yaws=[0, 90], pitches=pitches
            )
    assert not (tmp_path / "out").exists()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is required")
def test_per_face_pitch_rig_matches_native_projected_rays(tmp_path):
    """Project a level oblique face beside a pitched reference, and match its rig ray."""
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
        yaws=[0, 45],
        pitches=[-20, 0],
    )
    assert [c["pitch_degrees"] for c in result["cameras"]] == [-20, 0]
    w, x, y, z = result["colmap_rig"]["cameras"][1]["cam_from_rig_rotation"]
    # The inverse quaternion turns the optical axis of this face into reference view 0.
    rx, ry, rz = 2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)
    pitch = math.radians(-20)
    py, pz = (
        math.cos(pitch) * ry - math.sin(pitch) * rz,
        math.sin(pitch) * ry + math.cos(pitch) * rz,
    )
    longitude = math.atan2(rx, pz)
    latitude = math.atan2(py, math.hypot(rx, pz))
    assert math.degrees(longitude) == pytest.approx(45, abs=1e-9)
    assert math.degrees(latitude) == pytest.approx(0, abs=1e-9)
    with Image.open(tmp_path / "projected/images/view-01/frame_000001.jpg") as output:
        red, green, _ = output.getpixel((64, 64))
        assert red == pytest.approx(128 + longitude * 128 / math.pi, abs=3)
        assert green == pytest.approx(128 + latitude * 256 / math.pi, abs=3)
