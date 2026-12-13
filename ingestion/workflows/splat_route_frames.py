"""Select drone video intervals whose camera looks at sensor rows, from DJI SRT records.

A drone route that crosses a field can record transit footage inside the field boundary.
This module reads the per-frame position and gimbal angles of each DJI SRT sidecar, keeps the
frames whose estimated view lands near a sensor, and joins them into padded clip intervals.

The view estimate uses a nominal height above the rows, not the SRT ``rel_alt`` value. That
value is relative to the takeoff point and is often negative over sloped fields. A level camera
looks at the horizon and is treated as transit.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any

EARTH_RADIUS_M = 6371008.8
_FIELD = re.compile(r"([A-Za-z_]+)\s*:\s*([^\s\]\[,]+)")
_NO_POSITION = "no_position"
_START = re.compile(r"^(\d+):(\d\d):(\d\d)[,.](\d{1,3})\s*-->")


@dataclass(frozen=True)
class SrtFrame:
    """One DJI SRT record: frame counter, clip offset, camera time, position and gimbal."""

    frame: int
    offset_seconds: float
    duration_seconds: float
    camera_time: str
    latitude: float
    longitude: float
    relative_altitude_m: float | None
    gimbal_yaw_deg: float | None
    gimbal_pitch_deg: float | None


@dataclass(frozen=True)
class SrtTrack:
    """The positioned records of one sidecar, and whether its last record was cut off.

    ``frames_without_position`` counts complete records with no position or a zero position,
    such as the records after a landing.
    """

    frames: tuple[SrtFrame, ...]
    truncated: bool
    frames_without_position: int = 0


@dataclass(frozen=True)
class CoveragePolicy:
    """Settings for the view estimate and for joining covering frames into intervals."""

    nominal_height_m: float = 8.0
    coverage_radius_m: float = 15.0
    minimum_pitch_below_horizon_deg: float = 10.0
    bridge_seconds: float = 3.0
    minimum_interval_seconds: float = 3.0
    pad_seconds: float = 1.0
    split_tolerance_seconds: float = 0.5

    def __post_init__(self) -> None:
        for name in [
            "nominal_height_m",
            "coverage_radius_m",
            "minimum_pitch_below_horizon_deg",
            "minimum_interval_seconds",
        ]:
            if not getattr(self, name) > 0:
                raise ValueError(f"{name} must be positive")
        for name in ["bridge_seconds", "pad_seconds", "split_tolerance_seconds"]:
            if not getattr(self, name) >= 0:
                raise ValueError(f"{name} must not be negative")


def _float(fields: Mapping[str, str], name: str) -> float | None:
    value = fields.get(name)
    return None if value is None else float(value)


def _record(block: str) -> SrtFrame | str | None:
    """Return the frame of one SRT block, ``_NO_POSITION``, or None for an incomplete block."""
    lines = [line.strip() for line in block.strip().splitlines()]
    if len(lines) < 5 or not lines[-1].endswith("</font>"):
        return None
    start = _START.match(lines[1])
    fields = dict(_FIELD.findall(" ".join(lines[2:])))
    if not start or not {"FrameCnt", "DiffTime"} <= fields.keys():
        return None
    latitude, longitude = _float(fields, "latitude"), _float(fields, "longitude")
    if latitude is None or longitude is None or latitude == longitude == 0:
        return _NO_POSITION
    hours, minutes, seconds, millis = start.groups()
    return SrtFrame(
        frame=int(fields["FrameCnt"]),
        offset_seconds=int(hours) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(millis.ljust(3, "0")) / 1000,
        duration_seconds=float(fields["DiffTime"].removesuffix("ms")) / 1000,
        camera_time=lines[3],
        latitude=latitude,
        longitude=longitude,
        relative_altitude_m=_float(fields, "rel_alt"),
        gimbal_yaw_deg=_float(fields, "gb_yaw"),
        gimbal_pitch_deg=_float(fields, "gb_pitch"),
    )


def parse_dji_srt(text: str) -> SrtTrack:
    """Parse the records of a DJI SRT sidecar.

    An incomplete last record marks the sidecar as truncated and is dropped. An incomplete
    record before the last one raises ``ValueError``, because the sidecar is damaged.
    """
    blocks = [
        block for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")) if block.strip()
    ]
    frames: list[SrtFrame] = []
    without_position = 0
    for number, block in enumerate(blocks, start=1):
        frame = _record(block)
        if frame is None:
            if number == len(blocks):
                return SrtTrack(tuple(frames), True, without_position)
            raise ValueError(f"Incomplete SRT record {number} of {len(blocks)}")
        if isinstance(frame, SrtFrame):
            frames.append(frame)
        else:
            without_position += 1
    return SrtTrack(tuple(frames), False, without_position)


def _metres(
    latitude: float, longitude: float, origin: tuple[float, float]
) -> tuple[float, float]:
    """Project a position to east and north metres from an origin, for distances under 1 km."""
    east = (
        math.radians(longitude - origin[1])
        * EARTH_RADIUS_M
        * math.cos(math.radians(origin[0]))
    )
    north = math.radians(latitude - origin[0]) * EARTH_RADIUS_M
    return east, north


def _view_offset(frame: SrtFrame, policy: CoveragePolicy) -> tuple[float, float] | None:
    """Return the east and north offset of the estimated view, or None for a level camera."""
    assert frame.gimbal_pitch_deg is not None and frame.gimbal_yaw_deg is not None
    below = -frame.gimbal_pitch_deg
    if below < policy.minimum_pitch_below_horizon_deg:
        return None
    reach = 0.0 if below >= 89.5 else policy.nominal_height_m / math.tan(math.radians(below))
    yaw = math.radians(frame.gimbal_yaw_deg)
    return reach * math.sin(yaw), reach * math.cos(yaw)


def _spans(covered: list[tuple[SrtFrame, list[str]]], policy: CoveragePolicy) -> list[dict]:
    """Join covering frames across short gaps and drop passes shorter than the minimum."""
    spans: list[dict] = []
    for frame, sensors in covered:
        if spans and frame.offset_seconds - spans[-1]["end"] <= policy.bridge_seconds:
            spans[-1]["end"] = frame.offset_seconds
            spans[-1]["sensors"].update(sensors)
        else:
            spans.append(
                {
                    "start": frame.offset_seconds,
                    "end": frame.offset_seconds,
                    "sensors": set(sensors),
                }
            )
    return [s for s in spans if s["end"] - s["start"] >= policy.minimum_interval_seconds]


def _intervals(track: SrtTrack, spans: list[dict], policy: CoveragePolicy) -> list[dict]:
    """Pad each span inside the clip, merge overlaps, and bind frame numbers and times."""
    first, last = track.frames[0].offset_seconds, track.frames[-1].offset_seconds
    padded: list[dict] = []
    for span in spans:
        start = max(first, span["start"] - policy.pad_seconds)
        end = min(last, span["end"] + policy.pad_seconds)
        if padded and start <= padded[-1]["end"]:
            padded[-1]["end"] = max(end, padded[-1]["end"])
            padded[-1]["sensors"] |= span["sensors"]
        else:
            padded.append({"start": start, "end": end, "sensors": set(span["sensors"])})
    intervals = []
    for span in padded:
        inside = [f for f in track.frames if span["start"] <= f.offset_seconds <= span["end"]]
        intervals.append(
            {
                "first_frame": inside[0].frame,
                "last_frame": inside[-1].frame,
                "frames": len(inside),
                "start_seconds": round(inside[0].offset_seconds, 3),
                "end_seconds": round(inside[-1].offset_seconds, 3),
                "camera_time_start": inside[0].camera_time,
                "camera_time_end": inside[-1].camera_time,
                "sensors": sorted(span["sensors"]),
            }
        )
    return intervals


def _clip_report(
    clip: Mapping[str, Any],
    track: SrtTrack,
    sensors: Sequence[tuple[str, tuple[float, float]]],
    policy: CoveragePolicy,
) -> dict[str, Any]:
    """Classify each frame of one clip and return its intervals and counts."""
    covered = []
    level = without_gimbal = 0
    for frame in track.frames:
        if frame.gimbal_pitch_deg is None or frame.gimbal_yaw_deg is None:
            without_gimbal += 1
            continue
        offset = _view_offset(frame, policy)
        if offset is None:
            level += 1
            continue
        hits = []
        for sensor_id, origin in sensors:
            east, north = _metres(frame.latitude, frame.longitude, origin)
            if math.hypot(east + offset[0], north + offset[1]) <= policy.coverage_radius_m:
                hits.append(sensor_id)
        if hits:
            covered.append((frame, hits))
    heights = [
        f.relative_altitude_m for f in track.frames if f.relative_altitude_m is not None
    ]
    intervals = _intervals(track, _spans(covered, policy), policy) if track.frames else []
    return {
        "key": clip["key"],
        "video_key": clip.get("video_key"),
        "sha256": clip.get("sha256"),
        "frames": len(track.frames),
        "first_frame": track.frames[0].frame if track.frames else None,
        "last_frame": track.frames[-1].frame if track.frames else None,
        "first_camera_time": track.frames[0].camera_time if track.frames else None,
        "last_camera_time": track.frames[-1].camera_time if track.frames else None,
        "truncated": track.truncated,
        "camera_level_frames": level,
        "frames_without_gimbal": without_gimbal,
        "frames_without_position": track.frames_without_position,
        "covering_frames": len(covered),
        "relative_altitude_m": [min(heights), max(heights)] if heights else None,
        "intervals": intervals,
    }


def _break(
    before: SrtTrack, after: SrtTrack, keys: tuple[str, str], policy: CoveragePolicy
) -> dict[str, Any]:
    """Compare the end of one clip with the start of the next."""
    end, start = before.frames[-1], after.frames[0]
    gap = (
        datetime.fromisoformat(start.camera_time) - datetime.fromisoformat(end.camera_time)
    ).total_seconds() - end.duration_seconds
    if before.truncated:
        kind = "unknown_after_truncated_sidecar"
    elif abs(gap) <= policy.split_tolerance_seconds:
        kind = "file_split"
    else:
        kind = "recording_break"
    east, north = _metres(start.latitude, start.longitude, (end.latitude, end.longitude))
    return {
        "after": keys[0],
        "before": keys[1],
        "kind": kind,
        "gap_seconds": round(gap, 3),
        "jump_m": round(math.hypot(east, north), 2),
    }


def select_route_intervals(
    clips: Sequence[Mapping[str, Any]],
    sensors: Sequence[Mapping[str, Any]],
    policy: CoveragePolicy,
) -> dict[str, Any]:
    """Select the sensor-covering intervals of each clip of one drone route.

    Each clip names its SRT ``key``, ``video_key`` and ``sha256``, and carries the SRT
    ``text``. Each sensor names its ``sensor_id``, ``latitude`` and ``longitude``. Clips are
    ordered by their first camera time, and each boundary between clips is reported as a file
    split or a recording break.
    """
    if not sensors:
        raise ValueError("Select intervals against at least one sensor position")
    points = [
        (str(s["sensor_id"]), (float(s["latitude"]), float(s["longitude"]))) for s in sensors
    ]
    parsed = [(clip, parse_dji_srt(str(clip["text"]))) for clip in clips]
    parsed.sort(
        key=lambda item: (
            not item[1].frames,
            item[1].frames[0].camera_time if item[1].frames else "",
        )
    )
    reports = [_clip_report(clip, track, points, policy) for clip, track in parsed]
    breaks = [
        _break(a[1], b[1], (a[0]["key"], b[0]["key"]), policy)
        for a, b in zip(parsed, parsed[1:])
        if a[1].frames and b[1].frames
    ]
    holds = [f"truncated_sidecar:{clip['key']}" for clip, track in parsed if track.truncated]
    holds += [f"no_frames:{clip['key']}" for clip, track in parsed if not track.frames]
    selected = [i for report in reports for i in report["intervals"]]
    return {
        "policy": asdict(policy),
        "sensors": [sensor_id for sensor_id, _ in points],
        "clips": reports,
        "breaks": breaks,
        "holds": holds,
        "summary": {
            "clips": len(reports),
            "frames": sum(r["frames"] for r in reports),
            "camera_level_frames": sum(r["camera_level_frames"] for r in reports),
            "covering_frames": sum(r["covering_frames"] for r in reports),
            "intervals": len(selected),
            "selected_frames": sum(i["frames"] for i in selected),
            "selected_seconds": round(
                sum(i["end_seconds"] - i["start_seconds"] for i in selected), 3
            ),
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Print the interval report of local SRT sidecars for the sensors of named blocks."""
    from ingestion.catalog.sensor_catalog import sensor_records_from_csv

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("srt", nargs="+", type=Path)
    parser.add_argument(
        "--block",
        action="append",
        required=True,
        help="sensor-sheet block name, such as 'B North'; repeat for more blocks",
    )
    parser.add_argument("--sensors", default="gis/data/IHV Sensors.csv")
    parser.add_argument("--source-prefix", default="", help="S3 prefix of the sidecars")
    parser.add_argument(
        "--nominal-height-m", type=float, default=CoveragePolicy.nominal_height_m
    )
    parser.add_argument(
        "--coverage-radius-m", type=float, default=CoveragePolicy.coverage_radius_m
    )
    args = parser.parse_args(argv)
    sensors = [
        s
        for s in sensor_records_from_csv(args.sensors, influx_source=None)
        if s.get("block_id") in args.block
    ]
    clips = []
    for path in args.srt:
        data = path.read_bytes()
        key = args.source_prefix + path.name
        clips.append(
            {
                "key": key,
                "video_key": key[: -len(path.suffix)] + ".MP4",
                "sha256": hashlib.sha256(data).hexdigest(),
                "text": data.decode("utf-8"),
            }
        )
    policy = CoveragePolicy(
        nominal_height_m=args.nominal_height_m, coverage_radius_m=args.coverage_radius_m
    )
    print(json.dumps(select_route_intervals(clips, sensors, policy), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
