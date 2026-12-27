"""Find the home shots of each flight and leave them out of the ODM photo list.

A home shot is a capture in or near blocks I, H2, or H4, where our drones take off and land,
that is not part of a survey: a launch or landing shot, or a descent to the pad or the panel
in the middle of a flight. The direct-ODM processor embeds this self-contained module
in the pinned ODM container. It reads the verified ``images.json`` of the metadata preflight,
moves every band of each home shot to ``images/home-shots/`` in the scratch workspace, and
writes ``images.json`` again without them. The source objects in S3 do not change.

The rule, per flight:

1. Order the captures by name, which is time and then capture number.
2. Walk from the start, and from the end, and take each capture in or within 30 m of I, H2,
   or H4, up to the first capture that is not.
3. Keep such a capture only when it is a survey capture inside the mapped area of the set:
   it lies in a block or route that the set maps, or within 2 m of one, as a line planned on
   the edge of a block does, its gap to the next capture toward the route
   is at most 1.5 times the median trigger interval, and it moves at half the median speed of
   the flight or faster. Every other one is a home shot.
4. End each walk at the first run of three survey captures, where the survey starts. So a
   survey of a home block keeps every capture after its launch, also a hover at the end of a
   line or a camera station just outside the block, as an oblique flight has. The walk from
   the end stops where the walk from the start ended.
5. Between the walks, take each capture in or within 30 m of I, H2, or H4 that moves at less
   than half the median speed and either lies at least 12 m below the median altitude of the
   flight, or lies outside the mapped area with no other capture number within the sequence
   gap on either side. The first is a descent to the pad or the panel, as on 2026-06-01,
   2026-06-17, and 2026-08-17. The second is a lone capture over the pad, as the ``point0``
   shots at the start of each mission of 2026-03-25. A hover at the end of a survey line keeps
   its altitude and its neighbours, so it stays.

So a Big 2 route capture over a home block stays, and a launch or landing shot does not. A
survey line of H5 that crosses a corner of H4 keeps its captures in H5 and loses those in H4.
A set with no known mapped area loses all such captures. ``odm-home-shot-review.json`` names
each home shot with its reasons and facts, and the first and last capture of each flight. The
reflectance step of ``ingestion/odm/image/panel_factors.py`` reads both.
"""

from __future__ import annotations

import calendar
import json
import math
import re
import statistics
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HOME_BLOCKS = ("I", "H2", "H4")
NEAR_HOME_M = 30.0
SEQUENCE_GAP_FACTOR = 1.5
SURVEY_SPEED_FACTOR = 0.5
# Consecutive survey captures that end a walk: one survey capture alone can sit in a launch.
SURVEY_RUN = 3
# A capture near home this far below the median altitude of its flight descends to the pad.
# Survey captures near home in the M3M archive lie at most 10.4 m below it, descents 64 m.
PAD_DROP_M = 12.0
# A survey line on the edge of a block lies on either side of its drawn boundary.
MAPPED_AREA_MARGIN_M = 2.0
FLIGHT_GAP_S = 600
RESTART_DROP = 20
RESTART_GAP_S = 60
REVIEW_NAME = "odm-home-shot-review.json"
HELD_DIR = "images/home-shots"
SAVED_CACHE_NAME = "images.before-home-shots.json"

_STEM = re.compile(r"DJI_(\d{14})_(\d{4})")
_M_PER_DEGREE_LAT = 110_574.0
_M_PER_DEGREE_LON = 111_320.0

# GeoJSON MultiPolygon coordinates: polygons of rings of [lon, lat] points.
Polygons = Sequence[Sequence[Sequence[Sequence[float]]]]


@dataclass(frozen=True)
class Capture:
    """One capture of a flight, with all its band images.

    Attributes:
        stem: Capture name, ``DJI_YYYYMMDDHHMMSS_NNNN``.
        number: Capture number of the flight folder.
        time: Capture time in whole seconds from the epoch, from the name.
        lon: Longitude in degrees, or None without a position.
        lat: Latitude in degrees, or None without a position.
        speed: Horizontal speed in m/s, or None when the tags have no speed.
        images: Image names of the capture, one for each band.
        altitude: GPS altitude in metres, or None without one.
    """

    stem: str
    number: int
    time: int
    lon: float | None
    lat: float | None
    speed: float | None
    images: tuple[str, ...]
    altitude: float | None = None


def _inside_ring(lon: float, lat: float, ring: Sequence[Sequence[float]]) -> bool:
    """Return whether a point lies inside one closed or open ring, by ray casting."""

    hit = False
    count = len(ring)
    for index in range(count):
        x1, y1 = ring[index][0], ring[index][1]
        x2, y2 = ring[(index + 1) % count][0], ring[(index + 1) % count][1]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def inside(lon: float, lat: float, polygons: Polygons) -> bool:
    """Return whether a point lies in one polygon, inside its outer ring and no hole."""

    return any(
        polygon
        and _inside_ring(lon, lat, polygon[0])
        and not any(_inside_ring(lon, lat, hole) for hole in polygon[1:])
        for polygon in polygons
    )


def distance_m(lon: float, lat: float, polygons: Polygons) -> float:
    """Return 0 inside the polygons, else the distance in metres to their nearest edge.

    The edges go to a local plane around the point, which is exact to centimetres at the
    scale of the vineyard.
    """

    if inside(lon, lat, polygons):
        return 0.0
    kx = _M_PER_DEGREE_LON * math.cos(math.radians(lat))
    best = math.inf
    for polygon in polygons:
        for ring in polygon:
            points = [((p[0] - lon) * kx, (p[1] - lat) * _M_PER_DEGREE_LAT) for p in ring]
            for index, (ax, ay) in enumerate(points):
                bx, by = points[(index + 1) % len(points)]
                dx, dy = bx - ax, by - ay
                length = dx * dx + dy * dy
                t = 0.0 if length == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length))
                best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def captures_from_photos(photos: Sequence[Mapping[str, Any]]) -> list[Capture]:
    """Group the photos of an ODM ``images.json`` into captures, in name order.

    Photos without a ``DJI_YYYYMMDDHHMMSS_NNNN`` name form no capture, so the rule keeps them.
    """

    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for photo in photos:
        hit = _STEM.search(str(photo.get("filename") or ""))
        if hit:
            grouped.setdefault(hit.group(0), []).append(photo)
    captures = []
    for stem in sorted(grouped):
        rows = sorted(grouped[stem], key=lambda row: str(row["filename"]))
        digits, number = stem[4:18], int(stem[19:])
        seconds = calendar.timegm(time.strptime(digits, "%Y%m%d%H%M%S"))
        located = next(
            (row for row in rows if _number(row.get("latitude")) is not None), rows[0]
        )
        lon, lat = _number(located.get("longitude")), _number(located.get("latitude"))
        sx, sy = _number(located.get("speed_x")), _number(located.get("speed_y"))
        captures.append(
            Capture(
                stem=stem,
                number=number,
                time=seconds,
                lon=lon if lat is not None else None,
                lat=lat if lon is not None else None,
                speed=math.hypot(sx, sy) if sx is not None and sy is not None else None,
                images=tuple(str(row["filename"]) for row in rows),
                altitude=_number(located.get("altitude")),
            )
        )
    return captures


def _number(value: object) -> float | None:
    """Return a finite JSON number as a float, else None."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def split_flights(captures: Sequence[Capture]) -> list[list[Capture]]:
    """Split captures in name order into flights.

    A new flight starts where the capture number falls back, as in the next folder of a
    joint set, by more than :data:`RESTART_DROP` or after more than :data:`RESTART_GAP_S`
    seconds. A small fall within a second or two is not a new flight: the M3M can number two
    captures of the same second out of order. A new flight also starts after more than
    :data:`FLIGHT_GAP_S` seconds.
    """

    flights: list[list[Capture]] = []
    for capture in captures:
        last = flights[-1][-1] if flights else None
        if last is None:
            flights.append([])
        else:
            gap = capture.time - last.time
            drop = last.number - capture.number
            if gap > FLIGHT_GAP_S or drop > 0 and (drop > RESTART_DROP or gap > RESTART_GAP_S):
                flights.append([])
        flights[-1].append(capture)
    return flights


def find_home_shots(
    captures: Sequence[Capture],
    *,
    home_blocks: Mapping[str, Polygons],
    mapped_area: Sequence[Polygons],
) -> list[dict[str, Any]]:
    """Return the home shots of the captures of one set, flight by flight.

    Args:
        captures: Captures of one set in name order, from :func:`captures_from_photos`.
        home_blocks: Polygons of I, H2, and H4 by block name.
        mapped_area: Polygons of the blocks and routes that the set maps near home. With an
            empty list, as for an unknown mapped area, no capture near home at either end of
            a flight stays.

    Returns:
        One record for each home shot, with its stem, its place (``first``, ``last``, or
        ``middle``), its reasons, and its capture facts.
    """

    shots: list[dict[str, Any]] = []
    for flight_index, flight in enumerate(split_flights(captures)):
        gaps = [b.time - a.time for a, b in zip(flight, flight[1:])]
        interval = statistics.median(gaps) if gaps else None
        speeds = [c.speed for c in flight if c.speed is not None]
        median_speed = statistics.median(speeds) if speeds else None
        altitudes = [c.altitude for c in flight if c.altitude is not None]
        median_altitude = statistics.median(altitudes) if altitudes else None
        nearest = [_nearest_home_block(c, home_blocks) for c in flight]
        facts = {
            "flight": flight_index,
            "trigger_interval_s": interval,
            "median_speed_ms": None if median_speed is None else round(median_speed, 1),
        }
        walked: set[int] = set()
        for end, indexes in (
            ("first", range(len(flight))),
            ("last", range(len(flight) - 1, -1, -1)),
        ):
            run = 0
            for index in indexes:
                if nearest[index][1] > NEAR_HOME_M or index in walked:
                    break
                walked.add(index)
                capture = flight[index]
                neighbour = index + 1 if end == "first" else index - 1
                gap = (
                    abs(flight[neighbour].time - capture.time)
                    if 0 <= neighbour < len(flight)
                    else None
                )
                reasons = _home_shot_reasons(capture, gap, interval, median_speed, mapped_area)
                if not reasons:
                    run += 1
                    if run == SURVEY_RUN:
                        break
                    continue
                run = 0
                drop = _altitude_drop(capture, median_altitude)
                shots.append(_shot(capture, nearest[index], end, reasons, gap, drop, facts))
        for index, capture in enumerate(flight):
            if index in walked or nearest[index][1] > NEAR_HOME_M:
                continue
            gap = _lone_gap(flight, index)
            reasons = _home_shot_reasons(capture, gap, interval, median_speed, mapped_area)
            drop = _altitude_drop(capture, median_altitude)
            if drop is not None and drop >= PAD_DROP_M:
                reasons.append("below_flight_altitude")
            alone = {"outside_mapped_area", "out_of_sequence"} <= set(reasons)
            if "below_survey_speed" in reasons and (
                "below_flight_altitude" in reasons or alone
            ):
                shots.append(
                    _shot(capture, nearest[index], "middle", reasons, gap, drop, facts)
                )
    return shots


def _shot(
    capture: Capture,
    nearest: tuple[str | None, float],
    end: str,
    reasons: list[str],
    gap: int | None,
    drop: float | None,
    facts: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the review record of one home shot, with the facts of its flight."""

    block, distance = nearest
    return {
        "stem": capture.stem,
        "end": end,
        "reasons": reasons,
        "home_block": block,
        "home_block_distance_m": round(distance, 1),
        "speed_ms": None if capture.speed is None else round(capture.speed, 1),
        "gap_to_route_s": gap,
        "altitude_drop_m": None if drop is None else round(drop, 1),
        "images": list(capture.images),
        **facts,
    }


def _altitude_drop(capture: Capture, median_altitude: float | None) -> float | None:
    """Return how far a capture lies below the median altitude of its flight, in metres."""

    if capture.altitude is None or median_altitude is None:
        return None
    return median_altitude - capture.altitude


def _lone_gap(flight: Sequence[Capture], index: int) -> int | None:
    """Return the gap in seconds to the nearer capture with another number, or None.

    The RGB image and the band images of one capture can carry names a second apart, so a
    capture can come twice with the same number.
    """

    capture = flight[index]
    gaps = []
    for step in (-1, 1):
        other = index + step
        while 0 <= other < len(flight) and flight[other].number == capture.number:
            other += step
        if 0 <= other < len(flight):
            gaps.append(abs(flight[other].time - capture.time))
    return min(gaps) if gaps else None


def _nearest_home_block(
    capture: Capture, home_blocks: Mapping[str, Polygons]
) -> tuple[str | None, float]:
    """Return the nearest home block of a capture and its distance, or infinity."""

    if capture.lon is None or capture.lat is None:
        return None, math.inf
    distances = {
        name: distance_m(capture.lon, capture.lat, polygons)
        for name, polygons in home_blocks.items()
    }
    if not distances:
        return None, math.inf
    name = min(distances, key=lambda key: distances[key])
    return name, distances[name]


def _home_shot_reasons(
    capture: Capture,
    gap: int | None,
    interval: float | None,
    median_speed: float | None,
    mapped_area: Sequence[Polygons],
) -> list[str]:
    """Return why a capture near home is a home shot, or nothing for a survey capture."""

    reasons = []
    if (
        capture.lon is None
        or capture.lat is None
        or not any(
            distance_m(capture.lon, capture.lat, polygons) <= MAPPED_AREA_MARGIN_M
            for polygons in mapped_area
        )
    ):
        reasons.append("outside_mapped_area")
    if gap is None or interval is None or gap > SEQUENCE_GAP_FACTOR * interval:
        reasons.append("out_of_sequence")
    if (
        capture.speed is None
        or not median_speed
        or capture.speed < SURVEY_SPEED_FACTOR * median_speed
    ):
        reasons.append("below_survey_speed")
    return reasons


def review_photo_list(
    photos: Sequence[Mapping[str, Any]], payload: Mapping[str, Any]
) -> tuple[list[Mapping[str, Any]], dict[str, Any]]:
    """Return the photos without home shots and the review record of the set.

    Args:
        photos: Parsed photos of ODM's ``images.json``.
        payload: ``home_blocks`` polygons by name, and ``mapped_area`` with its ``names`` and
            ``polygons``.

    Returns:
        The photos that enter ODM, and the review with the home shots and their counts.
    """

    home_blocks = payload["home_blocks"]
    mapped = payload["mapped_area"]
    captures = captures_from_photos(photos)
    flights = split_flights(captures)
    shots = find_home_shots(captures, home_blocks=home_blocks, mapped_area=mapped["polygons"])
    excluded = {name for shot in shots for name in shot["images"]}
    kept = [photo for photo in photos if str(photo.get("filename")) not in excluded]
    review = {
        "schema": 1,
        "rule": {
            "home_blocks": sorted(home_blocks),
            "near_home_m": NEAR_HOME_M,
            "sequence_gap_factor": SEQUENCE_GAP_FACTOR,
            "survey_speed_factor": SURVEY_SPEED_FACTOR,
            "survey_run": SURVEY_RUN,
            "pad_drop_m": PAD_DROP_M,
            "mapped_area_margin_m": MAPPED_AREA_MARGIN_M,
            "flight_gap_s": FLIGHT_GAP_S,
            "restart_drop": RESTART_DROP,
            "restart_gap_s": RESTART_GAP_S,
        },
        "mapped_area": list(mapped["names"]),
        "mapped_polygons_near_home": len(mapped["polygons"]),
        "photos": len(photos),
        "captures": len(captures),
        "flights": len(flights),
        "flight_ranges": [
            {
                "flight": index,
                "first": flight[0].stem,
                "last": flight[-1].stem,
                "captures": len(flight),
            }
            for index, flight in enumerate(flights)
        ],
        "photos_without_capture_name": len(photos) - sum(len(c.images) for c in captures),
        "home_shot_count": len(shots),
        "excluded_image_count": len(excluded),
        "photos_after_exclusion": len(kept),
        "home_shots": shots,
    }
    return kept, review


def leave_out_home_shots(workdir: Path, payload: Mapping[str, Any]) -> dict[str, Any]:
    """Move the home shots out of an ODM project and write its photo list without them.

    The verified ``images.json`` stays as ``images.before-home-shots.json`` so that a later
    attempt on the same workspace can restore it before its checks.

    Raises:
        SystemExit: If a home-shot image is missing, or if no photo would remain.
    """

    cache = workdir / "images.json"
    raw = cache.read_bytes()
    photos = json.loads(raw)
    kept, review = review_photo_list(photos, payload)
    if not kept:
        raise SystemExit("Every capture of the set is a home shot")
    if review["home_shot_count"]:
        held = workdir / HELD_DIR
        held.mkdir(parents=True, exist_ok=True)
        (workdir / SAVED_CACHE_NAME).write_bytes(raw)
        for shot in review["home_shots"]:
            for name in shot["images"]:
                source = workdir / "images" / name
                if not source.is_file():
                    raise SystemExit(f"Home-shot image is missing: {name}")
                source.rename(held / name)
        cache.write_text(json.dumps(kept, separators=(",", ":")), encoding="utf-8")
    (workdir / REVIEW_NAME).write_text(
        json.dumps(review, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return review


def main(argv: Sequence[str]) -> int:
    """Run the step on ``WORKDIR PAYLOAD_JSON`` and print the counts."""

    if len(argv) != 2:
        raise SystemExit("usage: home_shots.py WORKDIR PAYLOAD_JSON")
    review = leave_out_home_shots(Path(argv[0]), json.loads(argv[1]))
    print(
        f"Home shots left out: {review['home_shot_count']} captures, "
        f"{review['excluded_image_count']} images; "
        f"{review['photos_after_exclusion']} photos enter ODM"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
