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
    flights: int = 1,
    flight_gap: float = 15.0,
) -> Path:
    """Write an ODM workspace whose G cameras sit at the tag heading plus a difference.

    Args:
        root: Folder for the workspace.
        difference: Degrees added to the tag heading of shot i at minute t with tag heading h.
            Shot i of a later flight counts on from the last shot of the flight before it.
        shots: Number of G shots of each flight, on flight lines of 5 shots that alternate
            north and south.
        minutes: Capture time from the first to the last shot of each flight.
        pitch: Gimbal pitch of every shot.
        stamped: Whether the names carry the DJI time stamp.
        utc: Whether images.json carries the capture time of each shot.
        flipped: Number of shots, from the first, whose reconstructed camera is upside down.
        database_turn: Degrees between the images.json yaw and the tag heading, or None for a
            database without yaw.
        flights: Number of flights. Each one starts its capture numbers again, as a new DJI
            folder does.
        flight_gap: Minutes from the last shot of a flight to the first shot of the next.
    """
    work = root / "project"
    (work / "images").mkdir(parents=True)
    (work / "opensfm").mkdir()
    recon, database = {}, []
    for i in range(shots * flights):
        flight, number = divmod(i, shots)
        minute = flight * (minutes + flight_gap) + minutes * number / max(1, shots - 1)
        when = START + timedelta(minutes=minute)
        heading = 0.0 if (number // 5) % 2 == 0 else 180.0
        name = (
            f"DJI_{when:%Y%m%d%H%M%S}_{number:04d}_MS_G.TIF"
            if stamped
            else f"IMG_{i:04d}_MS_G.TIF"
        )
        xmp = (
            f'drone-dji:GimbalYawDegree="{heading:+.2f}" drone-dji:GimbalRollDegree="+0.00" '
            f'drone-dji:GimbalPitchDegree="{pitch:+.2f}"'
        )
        (work / "images" / name).write_bytes(b"II*\x00" + xmp.encode())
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
    _, line, residual = pose_gate.flight_lines(rows)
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


def _stamped(minute: float, number: int) -> dict[str, object]:
    """Return a row of a G shot taken at a minute after START with a capture number."""
    when = START + timedelta(minutes=minute)
    return {"name": f"DJI_{when:%Y%m%d%H%M%S}_{number:04d}_MS_G.TIF", "d": 0.0}


def test_a_ten_minute_gap_or_a_capture_number_restart_starts_a_new_flight() -> None:
    """Flights split as in the home-shot step: a long gap, or numbers that start again.

    A small fall of the number a second later is the same flight: the M3M can number two
    captures out of order.
    """
    rows = [
        _stamped(0.0, 1),
        _stamped(1.0, 2),
        _stamped(11.5, 3),  # 10.5 minutes after the last shot
        _stamped(12.0, 4),
        _stamped(14.0, 1),  # the numbers start again 2 minutes later
        _stamped(14.0, 3),
        _stamped(14.0 + 1 / 60, 2),  # a small fall one second later
    ]
    assert pose_gate.split_flights(rows) == [[0, 1], [2, 3], [4, 5, 6]]


def test_rows_without_a_capture_time_form_one_flight() -> None:
    """Without a time on every row, the gap cannot be measured, so the rows stay together."""
    rows: list[dict[str, object]] = [
        {"name": f"IMG_{i:04d}_MS_G.TIF", "d": 0.0} for i in range(4)
    ]
    assert pose_gate.split_flights(rows) == [[0, 1, 2, 3]]


def test_the_flight_split_is_the_split_of_the_home_shot_step() -> None:
    """The gate and the home-shot step give the same flights for the same captures."""
    from ingestion.odm.direct import home_shots

    minutes_and_numbers = [
        (0.0, 1), (0.5, 2), (1.0, 3), (10.9, 4), (11.0, 5), (21.1, 6),  # 9.9 and 10.1 minutes
        (21.5, 1), (21.5, 3), (21.52, 2), (23.0, 40), (23.5, 15), (30.0, 1),
    ]  # fmt: skip
    rows = [_stamped(minute, number) for minute, number in minutes_and_numbers]
    photos = [{"filename": row["name"]} for row in rows]
    expected = [
        [str(capture.images[0]) for capture in flight]
        for flight in home_shots.split_flights(home_shots.captures_from_photos(photos))
    ]
    got = [[rows[i]["name"] for i in flight] for flight in pose_gate.split_flights(rows)]
    assert got == expected
    assert len(got) == 4
    assert (pose_gate.FLIGHT_GAP_S, pose_gate.RESTART_DROP, pose_gate.RESTART_GAP_S) == (
        home_shots.FLIGHT_GAP_S,
        home_shots.RESTART_DROP,
        home_shots.RESTART_GAP_S,
    )


def test_each_flight_of_a_group_takes_its_own_line_and_offset(tmp_path: Path) -> None:
    """Two flights 2 and 2.5 degrees off in opposite ways are each a flat line.

    One line through both would change 4.5 degrees from the first flight to the second, which
    fails the change test.
    """
    work = _workspace(tmp_path, lambda i, t, h: -2.0 if i < 40 else 2.5, flights=2)
    result = pose_gate.measure(work)
    assert [f["shots"] for f in result["flights"]] == [40, 40]
    assert [r["flight"] for r in result["rows"]].count(2) == 40
    assert result["time_line"]["flights"] == 2
    check = pose_gate.heading_check(result)
    assert check["straightforward"], check["failed"]
    assert [f["offset"] for f in check["flights"]] == [-2.0, 2.5]
    first = result["flights"][0]
    assert first["first"] == result["rows"][0]["name"]
    assert first["last"] == "DJI_20260720162000_0039_MS_G.TIF"


def test_flights_that_one_line_cannot_follow_pass_the_gate(tmp_path: Path) -> None:
    """Three flights at -2.5, +2.5, and -2.5 degrees are each on their own line.

    One flat line at the median would leave the middle flight 5 degrees off.
    """
    work = _workspace(tmp_path, lambda i, t, h: 2.5 if 40 <= i < 80 else -2.5, flights=3)
    result = pose_gate.measure(work)
    assert result["within3_of_line"] == 1.0
    assert result["bad"] == 0
    assert pose_gate.gate_pass(result)


def test_a_failed_test_of_one_flight_names_the_flight(tmp_path: Path) -> None:
    """A second flight with a 4.4 degree offset fails only its own size test."""
    work = _workspace(tmp_path, lambda i, t, h: -1.0 if i < 40 else -4.4, flights=2)
    check = pose_gate.heading_check(pose_gate.measure(work))
    assert check["failed"] == ["flight 2: size of the median offset"]
    assert [f["straightforward"] for f in check["flights"]] == [True, False]


def _scattered(i: int, t: float, h: float) -> float:
    """Return a difference whose first shot of each line sits 6 degrees off the rest."""
    return -1.0 + (6.0 if i % 5 == 0 else 0.0)


def test_scatter_about_the_line_fails_the_check_and_the_gate(tmp_path: Path) -> None:
    """One camera in five 6 degrees off gives an RMS of 2.4 and 80% within 3 degrees."""
    result = pose_gate.measure(_workspace(tmp_path, _scattered))
    assert pose_gate.heading_check(result)["failed"] == ["RMS about the line"]
    assert result["within3_of_line"] == pytest.approx(0.8)
    assert not pose_gate.gate_pass(result)


def test_the_scatter_waiver_passes_only_the_scatter_tests(tmp_path: Path) -> None:
    """With our waiver, the RMS test and the within-3 share pass, and say so in the record."""
    result = pose_gate.measure(_workspace(tmp_path, _scattered))
    check = pose_gate.heading_check(result, accept_scatter=True)
    assert check["straightforward"], check["failed"]
    assert check["accept_scatter"] is True
    (rms,) = [test for test in check["tests"] if test["test"] == "RMS about the line"]
    assert rms["waived"] is True and rms["value"] > pose_gate.RMS_LIMIT_DEG
    assert pose_gate.gate_pass(result, accept_scatter=True)


def test_the_scatter_waiver_keeps_bad_cameras_and_the_other_tests(tmp_path: Path) -> None:
    """Flipped cameras still fail the gate, and a large offset still fails the check."""
    flipped = pose_gate.measure(_workspace(tmp_path / "a", _scattered, flipped=3))
    assert not pose_gate.gate_pass(flipped, accept_scatter=True)
    large = pose_gate.measure(_workspace(tmp_path / "b", lambda i, t, h: -4.4))
    check = pose_gate.heading_check(large, accept_scatter=True)
    assert check["failed"] == ["size of the median offset"]


@pytest.mark.parametrize("check", [False, True])
def test_the_command_records_the_scatter_waiver(tmp_path: Path, check: bool) -> None:
    """``--accept-scatter`` passes a scattered set, and each record says that it was given."""
    work = _workspace(tmp_path, _scattered)
    out = tmp_path / "out.json"
    argv = (["--heading-check"] if check else []) + ["--accept-scatter", str(work), str(out)]
    assert pose_gate.main(argv) == 0
    record = json.loads(out.read_text())
    assert record["straightforward" if check else "gate_pass"] is True
    assert record["accept_scatter"] is True
