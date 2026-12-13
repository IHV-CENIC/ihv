"""Select drone video intervals whose camera looks at sensor rows, from DJI SRT records."""

from datetime import datetime, timedelta
import math

import pytest

from ingestion.workflows.splat_route_frames import (
    CoveragePolicy,
    parse_dji_srt,
    select_route_intervals,
)

FIELDS = (
    "[iso: 100] [shutter: 1/2543.29] [fnum: 2.8] [ev: 0] [color_md : default] "
    "[ae_meter_md: 1] [focal_len: 24.00] [dzoom_ratio: 1.00], "
)
SAMPLE = (
    "1\n00:00:00,000 --> 00:00:00,033\n"
    '<font size="28">FrameCnt: 1, DiffTime: 33ms\n'
    "2026-07-23 13:50:19.303\n"
    + FIELDS
    + "[latitude: 38.461463] [longitude: -122.894972] [rel_alt: -26.238 abs_alt: 4.511] "
    "[gb_yaw: -5.5 gb_pitch: -34.9 gb_roll: 0.0] </font>\n\n"
    "2\n00:00:00,033 --> 00:00:00,066\n"
    '<font size="28">FrameCnt: 2, DiffTime: 33ms\n'
    "2026-07-23 13:50:19.334\n"
    + FIELDS
    + "[latitude: 38.461470] [longitude: -122.894980] [rel_alt: -26.100 abs_alt: 4.600] "
    "[gb_yaw: 170.2 gb_pitch: -89.9 gb_roll: 0.0] </font>\n\n"
)
SENSOR = {"sensor_id": "sensor:a", "latitude": 38.46, "longitude": -122.89}
METRES_PER_DEGREE = math.radians(1) * 6371008.8


def _srt(points, *, start="2026-07-23 13:00:00.000", step=1.0):
    """Write SRT blocks for (north metres from the sensor, gimbal pitch, gimbal yaw) points."""
    first = datetime.fromisoformat(start)
    blocks = []
    for index, (north, pitch, yaw) in enumerate(points, start=1):
        offset = (index - 1) * step
        stamp = first + timedelta(seconds=offset)
        latitude = SENSOR["latitude"] + north / METRES_PER_DEGREE
        start_text = (
            f"{int(offset // 3600):02}:{int(offset % 3600 // 60):02}:{offset % 60:06.3f}"
        )
        blocks.append(
            f"{index}\n{start_text.replace('.', ',')} --> 00:00:00,000\n"
            f'<font size="28">FrameCnt: {index}, DiffTime: {int(step * 1000)}ms\n'
            f"{stamp.isoformat(sep=' ', timespec='milliseconds')}\n"
            f"[iso: 100] [latitude: {latitude:.7f}] [longitude: {SENSOR['longitude']}] "
            f"[rel_alt: 8.0 abs_alt: 40.0] "
            f"[gb_yaw: {yaw} gb_pitch: {pitch} gb_roll: 0.0] </font>\n"
        )
    return "\n".join(blocks) + "\n"


def _clip(text, key="route/DJI_0001_D.SRT"):
    return {"key": key, "video_key": key[:-4] + ".MP4", "sha256": "0" * 64, "text": text}


def test_parser_reads_position_time_and_gimbal_from_each_frame():
    """Keep the frame counter, clip offset, camera time, position, height and gimbal angles."""
    track = parse_dji_srt(SAMPLE)

    assert not track.truncated
    assert [f.frame for f in track.frames] == [1, 2]
    first, second = track.frames
    assert first.offset_seconds == 0
    assert second.offset_seconds == pytest.approx(0.033)
    assert first.camera_time == "2026-07-23 13:50:19.303"
    assert (first.latitude, first.longitude) == (38.461463, -122.894972)
    assert first.relative_altitude_m == -26.238
    assert (first.gimbal_yaw_deg, first.gimbal_pitch_deg) == (-5.5, -34.9)
    assert second.gimbal_pitch_deg == -89.9
    assert first.duration_seconds == pytest.approx(0.033)


def test_parser_marks_a_sidecar_cut_inside_its_last_frame():
    """Drop a partial final record and report the sidecar as truncated."""
    track = parse_dji_srt(SAMPLE.rstrip()[:-60])

    assert track.truncated
    assert [f.frame for f in track.frames] == [1]


def test_level_camera_transit_over_a_sensor_is_not_selected():
    """Select downward views near the sensor and leave level ferry footage out."""
    survey = [(north, -35.0, 0.0) for north in range(-60, 61, 2)]
    ferry = [(north, 0.0, 0.0) for north in range(-60, 61, 2)]
    report = select_route_intervals(
        [_clip(_srt(survey + ferry))], [SENSOR], CoveragePolicy(pad_seconds=0)
    )

    clip = report["clips"][0]
    # The view lands 8 / tan(35 deg) = 11.4 m ahead, so it covers the sensor from 26.4 m
    # before it to 3.6 m past it.
    assert len(clip["intervals"]) == 1
    interval = clip["intervals"][0]
    assert interval["first_frame"] == 18
    assert interval["last_frame"] == 32
    assert interval["sensors"] == ["sensor:a"]
    assert clip["camera_level_frames"] == len(ferry)
    assert clip["covering_frames"] == 15
    assert report["summary"]["selected_frames"] == 15
    assert report["holds"] == []


def test_short_gaps_bridge_and_short_passes_drop():
    """Bridge a short gap in coverage, then drop a pass shorter than the minimum."""
    away = (200, -35.0, 0.0)
    near = (-10, -35.0, 0.0)
    points = [near] * 4 + [away] * 2 + [near] * 4 + [away] * 10 + [near] * 2 + [away] * 3
    policy = CoveragePolicy(bridge_seconds=3, minimum_interval_seconds=3, pad_seconds=1)
    report = select_route_intervals([_clip(_srt(points))], [SENSOR], policy)

    intervals = report["clips"][0]["intervals"]
    assert [(i["first_frame"], i["last_frame"]) for i in intervals] == [(1, 11)]
    assert intervals[0]["start_seconds"] == 0
    assert intervals[0]["end_seconds"] == 10


def test_breaks_tell_a_file_split_from_a_recording_break():
    """Treat a continuous next clip as a file split and a later one as a recording break."""
    points = [(-10, -35.0, 0.0)] * 5
    first = _clip(_srt(points, start="2026-07-23 13:00:00.000"), "r/DJI_0001_D.SRT")
    split = _clip(_srt(points, start="2026-07-23 13:00:05.000"), "r/DJI_0002_D.SRT")
    later = _clip(_srt(points, start="2026-07-23 13:01:00.000"), "r/DJI_0003_D.SRT")
    report = select_route_intervals([later, first, split], [SENSOR], CoveragePolicy())

    assert [clip["key"] for clip in report["clips"]] == [
        "r/DJI_0001_D.SRT",
        "r/DJI_0002_D.SRT",
        "r/DJI_0003_D.SRT",
    ]
    assert [(b["kind"], b["gap_seconds"]) for b in report["breaks"]] == [
        ("file_split", 0.0),
        ("recording_break", 50.0),
    ]
    assert report["breaks"][1]["jump_m"] == pytest.approx(0, abs=0.01)


def test_truncated_sidecar_holds_its_clip_and_the_next_break():
    """Hold coverage after the cut, and do not call the next boundary a file split."""
    points = [(-10, -35.0, 0.0)] * 5
    cut = _clip(_srt(points)[:-40], "r/DJI_0001_D.SRT")
    after = _clip(_srt(points, start="2026-07-23 13:00:05.000"), "r/DJI_0002_D.SRT")
    report = select_route_intervals([cut, after], [SENSOR], CoveragePolicy())

    assert report["holds"] == ["truncated_sidecar:r/DJI_0001_D.SRT"]
    assert report["clips"][0]["truncated"] is True
    assert report["breaks"][0]["kind"] == "unknown_after_truncated_sidecar"


def test_frames_without_gimbal_angles_are_counted_and_not_selected():
    """Count a frame with no gimbal record apart and keep it out of the selection."""
    text = _srt([(-10, -35.0, 0.0)] * 3).replace(
        " [gb_yaw: 0.0 gb_pitch: -35.0 gb_roll: 0.0]", ""
    )
    report = select_route_intervals([_clip(text)], [SENSOR], CoveragePolicy())

    assert report["clips"][0]["frames_without_gimbal"] == 3
    assert report["clips"][0]["intervals"] == []


@pytest.mark.parametrize(
    "field",
    [
        "nominal_height_m",
        "coverage_radius_m",
        "minimum_pitch_below_horizon_deg",
        "minimum_interval_seconds",
    ],
)
def test_policy_rejects_nonpositive_values(field):
    """Reject a policy that could select nothing or everything by accident."""
    with pytest.raises(ValueError, match=field):
        CoveragePolicy(**{field: 0})


def test_selection_needs_at_least_one_sensor():
    """Refuse to select intervals without a sensor position."""
    with pytest.raises(ValueError, match="sensor"):
        select_route_intervals([_clip(SAMPLE)], [], CoveragePolicy())


def test_complete_records_without_a_position_are_counted_apart():
    """Count a landing record with no position, or a zero position, and keep it out."""
    no_fix = SAMPLE.replace(
        "[latitude: 38.461470] [longitude: -122.894980] [rel_alt: -26.100 abs_alt: 4.600] "
        "[gb_yaw: 170.2 gb_pitch: -89.9 gb_roll: 0.0] ",
        "",
    )
    zero = SAMPLE.replace(
        "[latitude: 38.461470] [longitude: -122.894980]",
        "[latitude: 0.000000] [longitude: 0.000000]",
    )
    for text in [no_fix, zero]:
        track = parse_dji_srt(text)
        assert not track.truncated
        assert [f.frame for f in track.frames] == [1]
        assert track.frames_without_position == 1
    report = select_route_intervals([_clip(no_fix)], [SENSOR], CoveragePolicy())
    assert report["clips"][0]["frames_without_position"] == 1
