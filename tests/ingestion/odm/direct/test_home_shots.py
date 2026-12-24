"""Home shots of synthetic flights: launch and landing out, survey captures near home in."""

from __future__ import annotations

import calendar
import math
import time

from ingestion.odm.direct import home_shots
from ingestion.odm.direct.home_shots import Capture, find_home_shots

LON0, LAT0 = -122.896, 38.457
KX = 111_320.0 * math.cos(math.radians(LAT0))
KY = 110_574.0
START = calendar.timegm(time.strptime("20260724120000", "%Y%m%d%H%M%S"))
Row = tuple[float, float, float | None, int]


def point(x: float, y: float) -> list[float]:
    """Return lon/lat of a point x metres east and y metres north of the site origin."""
    return [LON0 + x / KX, LAT0 + y / KY]


def square(x0: float, y0: float, x1: float, y1: float) -> list[list[list[list[float]]]]:
    """Return one rectangle in local metres as MultiPolygon coordinates."""
    ring = [point(x0, y0), point(x1, y0), point(x1, y1), point(x0, y1), point(x0, y0)]
    return [[ring]]


HOME = {
    "I": square(0, 0, 100, 100),
    "H2": square(-1000, 0, -900, 100),
    "H4": square(1000, 1000, 1100, 1100),
}


def flight(rows: list[Row], *, first: int = 1, start: int = START) -> list[Capture]:
    """Return captures from (x, y, speed, seconds after start) rows, numbered from first."""
    captures = []
    for offset, (x, y, speed, seconds) in enumerate(rows):
        when = start + seconds
        stamp = time.strftime("%Y%m%d%H%M%S", time.gmtime(when))
        number = first + offset
        lon, lat = point(x, y)
        captures.append(
            Capture(f"DJI_{stamp}_{number:04d}", number, when, lon, lat, speed, ())
        )
    return captures


def survey(
    x0: float, y0: float, count: int, *, start: int, step: float = 20.0, speed: float = 10.0
) -> list[Row]:
    """Return a straight survey line of count captures two seconds apart."""
    return [(x0 + step * i, y0, speed, start + 2 * i) for i in range(count)]


def stems(shots: list[dict]) -> list[str]:
    """Return the capture numbers of the home shots."""
    return [shot["stem"][-4:] for shot in shots]


def test_launch_hover_over_home_and_landing_are_home_shots() -> None:
    """A hover over I before a survey of P, and the landing after it, never enter ODM."""
    rows: list[Row] = [(50, 50, 0.0, 0), (52, 50, 0.4, 40)]
    rows += survey(500, 300, 30, start=100)
    rows += [(50, 52, 2.0, 400), (50, 50, 0.0, 403)]
    shots = find_home_shots(
        flight(rows), home_blocks=HOME, mapped_area=[square(400, 200, 1200, 500)]
    )
    assert stems(shots) == ["0001", "0002", "0034", "0033"]
    assert [shot["end"] for shot in shots] == ["first", "first", "last", "last"]
    assert all("outside_mapped_area" in shot["reasons"] for shot in shots)
    assert shots[0]["home_block"] == "I" and shots[0]["home_block_distance_m"] == 0.0


def test_big2_route_captures_over_home_stay_and_its_launch_shot_does_not() -> None:
    """A route that maps the home blocks keeps its survey captures over I."""
    rows: list[Row] = [(50, 50, 0.0, 0)]
    rows += survey(5, 20, 20, start=60)
    route = square(-300, -300, 600, 400)
    shots = find_home_shots(flight(rows), home_blocks=HOME, mapped_area=[route])
    assert stems(shots) == ["0001"]
    assert shots[0]["reasons"] == ["out_of_sequence", "below_survey_speed"]
    assert shots[0]["gap_to_route_s"] == 60 and shots[0]["trigger_interval_s"] == 2


def test_h5_survey_line_keeps_its_captures_in_h5_and_drops_those_in_h4() -> None:
    """A survey line that crosses a corner of H4 loses only its captures in H4.

    This is H5 2025-08-27 ``_001``: seven leading captures in or near H4, 3 to 5 m/s and 2 to
    3 s apart. Only the three inside H4, outside the mapped H5, are home shots.
    """
    h4 = square(0, 0, 100, 100)
    h5 = square(-300, -400, 300, 0)
    home = {"I": square(2000, 0, 2100, 100), "H2": square(-2000, 0, -1900, 100), "H4": h4}
    line: list[Row] = [
        (10, -2, 3.3, 0),
        (25, 5, 4.8, 3),
        (40, 8, 4.7, 6),
        (55, 5, 3.5, 8),
        (70, -4, 4.7, 11),
        (85, -12, 4.8, 13),
        (100, -20, 4.8, 16),
    ]
    rows = line + [(115 + 12 * i, -40 - 10 * i, 4.8, 18 + 2 + 3 * i) for i in range(40)]
    shots = find_home_shots(flight(rows), home_blocks=home, mapped_area=[h5])
    assert stems(shots) == ["0002", "0003", "0004"]
    assert all(shot["reasons"] == ["outside_mapped_area"] for shot in shots)


def test_fast_return_over_home_outside_the_mapped_area_is_left_out() -> None:
    """A transit home at route height and in sequence is still a home shot of a P map."""
    rows = survey(500, 300, 40, start=0)
    rows += [(125, 60, 13.0, 80), (110, 55, 13.0, 82), (60, 50, 5.7, 84), (50, 50, 0.0, 86)]
    shots = find_home_shots(
        flight(rows), home_blocks=HOME, mapped_area=[square(400, 200, 1400, 500)]
    )
    assert stems(shots) == ["0044", "0043", "0042", "0041"]
    assert shots[-1]["reasons"] == ["outside_mapped_area"]


def test_without_a_mapped_area_near_home_every_capture_near_home_is_left_out() -> None:
    """An unknown or distant mapped area keeps no capture near home, not even a survey one."""
    rows = survey(10, 50, 5, start=0) + survey(300, 300, 30, start=10)
    shots = find_home_shots(flight(rows), home_blocks=HOME, mapped_area=[])
    assert stems(shots) == ["0001", "0002", "0003", "0004", "0005"]


def test_a_survey_of_a_home_block_keeps_its_slow_and_outside_captures() -> None:
    """A survey of H4 loses only its launch and landing shots, not captures between them.

    This is H4 2025-12-16 ``_008``, an oblique survey of H4 from launch to landing. Each
    capture lies in or near H4, so the walk from the first capture covered the whole flight,
    and 75 of its 341 captures left ODM: hovers at the ends of its lines and camera stations
    just outside H4. Each walk now ends at the first run of survey captures.
    """
    h4 = HOME["H4"]
    rows: list[Row] = [(1050, 1050, 0.0, 0)]
    seconds = 60
    for line in range(4):
        y = 1010 + 25 * line
        rows += [(1010 + 20 * i, y, 1.4, seconds + 3 * i) for i in range(5)]
        seconds += 15
        rows += [(1110, y, 0.0, seconds), (1115, y + 12, 0.0, seconds + 3)]
        seconds += 6
    rows += [(1050, 1050, 0.0, seconds + 90)]
    shots = find_home_shots(flight(rows), home_blocks=HOME, mapped_area=[h4])
    # The hovers after the last line come before the last run of survey captures.
    assert stems(shots) == ["0001", "0030", "0029", "0028"]
    assert [shot["end"] for shot in shots] == ["first", "last", "last", "last"]


def test_a_survey_line_on_the_edge_of_the_mapped_block_stays() -> None:
    """A line flown on the edge of H4 stays, a metre outside its drawn boundary or not.

    In H4 2025-12-16 ``_008`` the last line ran on the edge of H4, under 0.5 m outside the
    boundary, and a hover broke the run of survey captures before it.
    """
    rows: list[Row] = [(1050, 1050, 0.0, 0)]
    rows += [(1010 + 20 * i, 1050, 1.4, 60 + 3 * i) for i in range(5)]
    rows += [(1095, 1101, 1.4, 75 + 3 * i) for i in range(5)]
    rows += [(1050, 1050, 0.0, 200)]
    shots = find_home_shots(flight(rows), home_blocks=HOME, mapped_area=[HOME["H4"]])
    assert stems(shots) == ["0001", f"{len(rows):04d}"]


def test_joint_sets_split_into_flights_by_capture_number() -> None:
    """Each flight of a joint photo list has its own launch. A swapped pair splits nothing."""
    first = flight([(50, 50, 0.0, 0)] + survey(400, 300, 20, start=60))
    second = flight([(50, 50, 0.0, 600)] + survey(400, 350, 20, start=660))
    assert len(home_shots.split_flights(first + second)) == 2
    swapped = list(first)
    a, b = swapped[5], swapped[6]
    swapped[5] = Capture(a.stem, b.number, a.time, a.lon, a.lat, a.speed, ())
    swapped[6] = Capture(b.stem, a.number, b.time, b.lon, b.lat, b.speed, ())
    assert len(home_shots.split_flights(swapped)) == 1
    shots = find_home_shots(first + second, home_blocks=HOME, mapped_area=[])
    found = [(shot["flight"], shot["stem"][-4:]) for shot in shots]
    assert found == [(0, "0001"), (1, "0001")]


def test_photo_list_loses_every_band_of_a_home_shot_and_keeps_unnamed_photos() -> None:
    """All four bands of a home shot leave the photo list, and the review counts them."""
    captures = flight([(50, 50, 0.0, 0)] + survey(400, 300, 12, start=60))
    photos = [
        {
            "filename": f"{capture.stem}_MS_{band}.TIF",
            "longitude": capture.lon,
            "latitude": capture.lat,
            "speed_x": capture.speed,
            "speed_y": 0.0,
        }
        for capture in captures
        for band in ("G", "R", "RE", "NIR")
    ] + [{"filename": "panel.TIF", "longitude": None, "latitude": None}]
    payload = {
        "home_blocks": HOME,
        "mapped_area": {"names": ["P"], "polygons": [square(300, 200, 1000, 500)]},
    }
    kept, review = home_shots.review_photo_list(photos, payload)
    assert len(kept) == len(photos) - 4
    left_out = {photo["filename"] for photo in photos} - {photo["filename"] for photo in kept}
    assert left_out == {
        f"{captures[0].stem}_MS_{band}.TIF" for band in ("G", "R", "RE", "NIR")
    }
    assert review["home_shot_count"] == 1
    assert review["excluded_image_count"] == 4
    assert review["photos_without_capture_name"] == 1
    assert review["mapped_area"] == ["P"]
    assert review["flights"] == 1
    assert review["flight_ranges"] == [
        {"flight": 0, "first": captures[0].stem, "last": captures[-1].stem, "captures": 13}
    ]


def test_review_gives_the_first_and_last_capture_of_each_flight() -> None:
    """The reflectance step assigns each photo to a flight from these ranges."""
    first = flight([(50, 50, 0.0, 0)] + survey(400, 300, 20, start=60))
    second = flight([(50, 50, 0.0, 600)] + survey(400, 350, 20, start=660))
    photos = [
        {"filename": f"{c.stem}_MS_G.TIF", "longitude": c.lon, "latitude": c.lat}
        for c in first + second
    ]
    payload = {"home_blocks": HOME, "mapped_area": {"names": [], "polygons": []}}
    _, review = home_shots.review_photo_list(photos, payload)
    assert [(r["first"], r["last"], r["captures"]) for r in review["flight_ranges"]] == [
        (first[0].stem, first[-1].stem, 21),
        (second[0].stem, second[-1].stem, 21),
    ]
    assert {shot["flight"] for shot in review["home_shots"]} == {0, 1}
