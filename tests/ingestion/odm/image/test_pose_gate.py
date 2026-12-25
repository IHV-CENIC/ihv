"""Tests for the pose gate and heading check of ``ingestion/odm/image/pose_gate.py``."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from ingestion.odm.image import pose_gate

START = datetime(2026, 7, 20, 16, 0, 0)


def _axis_angle(rotation: np.ndarray) -> list[float]:
    """Return the axis-angle vector of a rotation matrix, through its unit quaternion."""
    m = rotation
    w = math.sqrt(max(0.0, 1.0 + m[0, 0] + m[1, 1] + m[2, 2])) / 2.0
    x = math.copysign(
        math.sqrt(max(0.0, 1.0 + m[0, 0] - m[1, 1] - m[2, 2])) / 2.0, m[2, 1] - m[1, 2]
    )
    y = math.copysign(
        math.sqrt(max(0.0, 1.0 - m[0, 0] + m[1, 1] - m[2, 2])) / 2.0, m[0, 2] - m[2, 0]
    )
    z = math.copysign(
        math.sqrt(max(0.0, 1.0 - m[0, 0] - m[1, 1] + m[2, 2])) / 2.0, m[1, 0] - m[0, 1]
    )
    vector = np.array([x, y, z])
    norm = float(np.linalg.norm(vector))
    if norm < 1e-12:
        return [0.0, 0.0, 0.0]
    angle = 2.0 * math.atan2(norm, w)
    return list(vector / norm * angle)


def _workspace(
    root: Path,
    difference: Callable[[int, float, float], float],
    *,
    shots: int = 40,
    minutes: float = 20.0,
    pitch: float = -90.0,
    stamped: bool = True,
    utc: bool = False,
    flipped: int = 0,
    database_turn: float | None = 0.0,
) -> Path:
    """Write an ODM workspace whose G cameras sit at the tag heading plus a difference.

    Args:
        root: Folder for the workspace.
        difference: Degrees added to the tag heading of shot i at minute t with tag heading h.
        shots: Number of G shots, on flight lines of 5 shots that alternate north and south.
        minutes: Capture time from the first to the last shot.
        pitch: Gimbal pitch of every shot.
        stamped: Whether the names carry the DJI time stamp.
        utc: Whether images.json carries the capture time of each shot.
        flipped: Number of shots, from the first, whose reconstructed camera is upside down.
        database_turn: Degrees between the images.json yaw and the tag heading, or None for a
            database without yaw.
    """
    work = root / "project"
    (work / "images").mkdir(parents=True)
    (work / "opensfm").mkdir()
    recon, database = {}, []
    for i in range(shots):
        when = START + timedelta(minutes=minutes * i / max(1, shots - 1))
        heading = 0.0 if (i // 5) % 2 == 0 else 180.0
        name = (
            f"DJI_{when:%Y%m%d%H%M%S}_{i:04d}_MS_G.TIF" if stamped else f"IMG_{i:04d}_MS_G.TIF"
        )
        xmp = (
            f'drone-dji:GimbalYawDegree="{heading:+.2f}" drone-dji:GimbalRollDegree="+0.00" '
            f'drone-dji:GimbalPitchDegree="{pitch:+.2f}"'
        )
        (work / "images" / name).write_bytes(b"II*\x00" + xmp.encode())
        minute = minutes * i / max(1, shots - 1)
        seen = heading + difference(i, minute, heading)
        rotation = pose_gate.tag_rotation(seen, pitch)
        if i < flipped:
            rotation = np.diag([1.0, -1.0, -1.0]) @ rotation
        recon[name] = {"rotation": _axis_angle(rotation)}
        record: dict[str, object] = {"filename": name}
        if utc:
            record["utc_time"] = when.timestamp() * 1000.0
        if database_turn is not None:
            record["yaw"] = pose_gate.turn(heading + database_turn, 0.0)
        database.append(record)
    (work / "opensfm" / "reconstruction.json").write_text(json.dumps([{"shots": recon}]))
    (work / "images.json").write_text(json.dumps(database))
    return work


def _failed(work: Path) -> list[str]:
    """Return the failed tests of the heading check of a workspace."""
    return pose_gate.heading_check(pose_gate.measure(work))["failed"]


def test_axis_angle_round_trip_gives_the_heading_and_tilt_back() -> None:
    """A camera written at a heading and tilt reads back at the same heading and tilt."""
    for heading, tilt in [(0.0, -90.0), (123.4, -60.0), (250.0, -45.0)]:
        rotation = pose_gate.axis_angle(_axis_angle(pose_gate.tag_rotation(heading, tilt)))
        got_heading, got_tilt = pose_gate.heading_and_tilt(rotation)
        assert got_tilt == pytest.approx(tilt, abs=1e-6)
        if tilt > -89.9:
            assert pose_gate.turn(got_heading, heading) == pytest.approx(0.0, abs=1e-6)


def test_a_flat_small_offset_is_a_straightforward_correction(tmp_path: Path) -> None:
    """A nadir set whose cameras sit 1.5 degrees from the tags passes every test."""
    work = _workspace(tmp_path, lambda i, t, h: -1.5 + 0.2 * math.sin(i))
    result = pose_gate.measure(work)
    check = pose_gate.heading_check(result)
    assert check["straightforward"], check["failed"]
    assert check["nadir"]
    assert check["offset"] == pytest.approx(-1.5, abs=0.25)
    assert pose_gate.gate_pass(result)


def test_a_drifting_set_fails_the_change_test(tmp_path: Path) -> None:
    """A heading that drifts 14 degrees in flight is not a straightforward correction."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0 - 0.7 * t)
    result = pose_gate.measure(work)
    assert "change along the time line" in pose_gate.heading_check(result)["failed"]
    # The gate tests the residual about the line, so the drift alone does not fail it.
    assert pose_gate.gate_pass(result)


def test_a_flat_large_offset_fails_only_the_size_test(tmp_path: Path) -> None:
    """A constant 4.4 degree offset, as on H2 2025-08-28 _004, gets the review flag."""
    work = _workspace(tmp_path, lambda i, t, h: -4.4)
    assert _failed(work) == ["size of the median offset"]


def test_an_offset_that_changes_with_the_flight_direction_fails_the_heading_terms(
    tmp_path: Path,
) -> None:
    """Lines flown north sit 1 degree off and lines flown south 2.8 degrees off."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0 if h == 0.0 else -2.8)
    assert _failed(work) == ["RMS drop from heading terms"]


@pytest.mark.parametrize("database_turn", [2.5, None])
def test_a_database_without_the_gimbal_heading_gets_the_review_flag(
    tmp_path: Path, database_turn: float | None
) -> None:
    """A stock ODM database, with the flight yaw or no yaw, stops the automatic offset."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0, database_turn=database_turn)
    assert _failed(work) == ["image database heading from the gimbal tags"]


def test_an_oblique_set_is_not_nadir(tmp_path: Path) -> None:
    """A set flown with the gimbal 60 degrees down fails the nadir test."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0, pitch=-60.0)
    check = pose_gate.heading_check(pose_gate.measure(work))
    assert not check["nadir"]
    assert check["median_tag_pitch"] == -60.0


def test_a_set_without_capture_times_gets_the_review_flag(tmp_path: Path) -> None:
    """Without a name stamp or utc_time, the drift cannot be measured."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0, stamped=False)
    failed = _failed(work)
    assert "capture time on every shot" in failed


def test_the_image_database_gives_the_time_without_a_name_stamp(tmp_path: Path) -> None:
    """The utc_time of images.json stands in for the DJI name stamp."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0 - 0.7 * t, stamped=False, utc=True)
    check = pose_gate.heading_check(pose_gate.measure(work))
    assert check["time_line"]["timed"]
    assert check["time_line"]["deg_per_min"] == pytest.approx(-0.7, abs=0.01)


def test_flipped_cameras_fail_the_gate_and_the_check(tmp_path: Path) -> None:
    """Three cameras turned upside down are bad cameras and outliers of the line."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0, flipped=3)
    result = pose_gate.measure(work)
    assert result["bad"] == 3
    assert not pose_gate.gate_pass(result)
    assert "share of cameras off the line" in pose_gate.heading_check(result)["failed"]


def test_cameras_that_follow_a_large_drift_are_not_bad(tmp_path: Path) -> None:
    """An oblique set whose heading drifts 22 degrees, as on Ce 2025-12-16 _005, passes.

    The cameras at the end of the flight sit more than 20 degrees from their tags, but on the
    line, so their rotation is measured from the line.
    """
    work = _workspace(tmp_path, lambda i, t, h: -0.85 * t, minutes=26.0, pitch=-60.0)
    result = pose_gate.measure(work)
    assert result["time_line"]["end"] == pytest.approx(-22.1, abs=0.1)
    assert result["bad"] == 0
    assert pose_gate.gate_pass(result)


def test_flipped_cameras_stay_bad_in_a_large_drift(tmp_path: Path) -> None:
    """The rotation from the line still finds cameras turned upside down."""
    work = _workspace(
        tmp_path, lambda i, t, h: -0.85 * t, minutes=26.0, pitch=-60.0, flipped=3
    )
    result = pose_gate.measure(work)
    assert result["bad"] == 3
    assert not pose_gate.gate_pass(result)


def test_missing_band_images_fail_the_kept_share(tmp_path: Path) -> None:
    """Band images that the reconstruction dropped lower the kept share."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0)
    for i in range(3):
        (work / "images" / f"DJI_20260720170000_{900 + i}_MS_G.TIF").write_bytes(b"II*\x00")
    result = pose_gate.measure(work)
    assert result["kept"] < pose_gate.GATE_SHARE
    assert result["kept_limit"] == pose_gate.GATE_SHARE
    assert not pose_gate.gate_pass(result)
    assert "share of band images kept" in pose_gate.heading_check(result)["failed"]


@pytest.mark.parametrize(("dropped", "passes"), [(3, True), (6, False)])
def test_an_oblique_set_needs_90_percent_of_its_images(
    tmp_path: Path, dropped: int, passes: bool
) -> None:
    """Oblique sets keep away from the trees of the block edges, so 90% of images is enough.

    40 of 43 band images (93%) pass, and 40 of 46 (87%) fail. A nadir set keeps the 95% limit.
    """
    work = _workspace(tmp_path, lambda i, t, h: -1.0, pitch=-60.0)
    for i in range(dropped):
        (work / "images" / f"DJI_20260720170000_{900 + i}_MS_G.TIF").write_bytes(b"II*\x00")
    result = pose_gate.measure(work)
    assert result["kept_limit"] == pose_gate.OBLIQUE_KEPT_SHARE
    assert pose_gate.gate_pass(result) is passes
    failed = pose_gate.heading_check(result)["failed"]
    assert ("share of band images kept" in failed) is not passes


def test_time_line_drops_far_cameras_from_the_second_fit() -> None:
    """One camera 30 degrees off leaves the fit, so the line keeps the drift of the rest."""
    rows: list[dict[str, object]] = [
        {"name": f"DJI_{START + timedelta(minutes=m):%Y%m%d%H%M%S}_x", "d": -1.0 - 0.5 * m}
        for m in range(10)
    ]
    rows[4]["d"] = -3.0 + 30.0
    line, residual = pose_gate.time_line(rows)
    assert line["outliers"] == 1
    assert line["deg_per_min"] == pytest.approx(-0.5, abs=1e-6)
    assert line["start"] == pytest.approx(-1.0, abs=1e-6)
    assert residual[4] == pytest.approx(30.0, abs=1e-6)


@pytest.mark.parametrize("check", [False, True])
def test_the_command_writes_its_record(tmp_path: Path, check: bool) -> None:
    """Each command writes a record with its verdict and exits 0."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0)
    out = tmp_path / "out.json"
    argv = (["--heading-check"] if check else []) + [str(work), str(out)]
    assert pose_gate.main(argv) == 0
    record = json.loads(out.read_text())
    assert record["straightforward" if check else "gate_pass"] is True
    assert len(record["rows"]) == 40
