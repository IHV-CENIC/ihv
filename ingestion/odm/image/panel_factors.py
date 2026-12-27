"""Measure our reflectance panel in the home shots of each flight and write the factor file.

ODM ``--radiometric-calibration camera`` divides each photo by the M3M sunlight reading. That
calibration is relative, so our panel sets the absolute scale. The panel is a Sentera 6X
Calibrated Reflectance Panel, version 2, with marker 63 of the ArUco 6x6 dictionary. Its
reflectance is G 0.1096, R 0.1081, RE 0.1069, and NIR 0.1049. The factor of a band is that
reflectance divided by the value that ODM's own radiometric code gives the panel.

The rule for each home shot of a flight:

1. The shot is 3 m to 15 m above takeoff (``drone-dji:RelativeAltitude``). A shot from the
   ground reads 12% to 15% low, because the open case lies next to the camera.
2. OpenCV finds marker 63 in a band, at up to 4 times the size. The RGB frame, where the set
   has one, gives the first guess of where the marker lies.
3. The panel lies 1.2 to 1.6 marker widths below the marker. Of the five spots there, each
   0.3 marker widths in radius, the flattest gives the panel value of the band. The spot needs
   20 pixels, a spread (standard deviation over mean) of at most 6%, and no saturated pixel.
4. The factor lies within 0.7 to 1.4 times the median factor of our survey.

A home shot that passes in at least one band is a panel shot. A flight takes the median of its
panel shots in each band. A band that no panel shot of the flight gives takes the panel shots
of the same camera date, from the other flights of the set and from our survey: the line
between the hovers before and after the middle of the flight, else the nearest hover, as
:func:`day_factors` explains. Within one day the factor follows the sun, but between days no
value that we measure predicts it, so a band of a day without a panel shot keeps the survey
median. A flight with no panel shot takes method ``day`` when its day fills a band, else
``median``.

In the ODM layer image the processor runs ``python3 /opt/ihv-odm/panel_factors.py WORKDIR``
after the home-shot step. The script reads ``odm-home-shot-review.json``, the photo list, and
the survey shots that the processor writes to ``odm-day-panel-shots.json``, and measures the
held home shots with ``opendm.multispectral.dn_to_reflectance``. It writes
``odm-reflectance-factors.json``, which maps each photo to its flight and each flight to its
factors. It also tags each home shot of the review with ``panel``.

The detection and the rule need only NumPy and OpenCV, so the tests and the survey table run
them outside the image.
"""

from __future__ import annotations

import calendar
import json
import math
import os
import re
import statistics
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

PANEL = {
    "name": "Sentera 6X Calibrated Reflectance Panel, version 2",
    "aruco_dictionary": "DICT_6X6_250",
    "aruco_id": 63,
    "source": (
        "https://support.senterasensors.com/home/sentera-calibrated-reflectance-panel/"
        "sentera-calibrated-reflectance-panel/specifications-and-coefficients"
    ),
}
BANDS = ("G", "R", "RE", "NIR")
REFLECTANCE = {"G": 0.1096, "R": 0.1081, "RE": 0.1069, "NIR": 0.1049}
# The median of the 14 panel shots from 3 m to 15 m of our survey, as
# ingestion/config/reflectance_panel_survey.json holds it. Each band has 13 values, because two
# shots miss the marker in some bands. Until December 26 the 7 shots of December 22 gave
# G 5.31, R 5.24, RE 4.74, and NIR 4.06.
MEDIAN_FACTORS = {"G": 5.41, "R": 5.24, "RE": 4.79, "NIR": 4.15}
HEIGHT_RANGE_M = (3.0, 15.0)
MIN_PANEL_PIXELS = 20
MAX_PANEL_CV = 0.06
SATURATED_DN = 65000
PLAUSIBLE_RATIO = (0.7, 1.4)
SPOT_STEPS = (1.2, 1.3, 1.4, 1.5, 1.6)
SPOT_RADIUS = 0.3
DETECTION_SCALES = (1, 2, 3, 4)
# OpenCV drops a marker whose perimeter is under 3% of the larger image side by default. Our
# marker is about 15 pixels wide in a band frame from 10 m, 2.3% of the side.
MIN_MARKER_PERIMETER_RATE = 0.005
GUESS_HALF_WIDTH = 200
# Our survey mapped the marker centre of the RGB frame to the band frames with this scale and
# row shift about the frame centres.
RGB_TO_BAND_SCALE = 0.565
RGB_TO_BAND_ROW_SHIFT = 30.0
# The band order of the search: the first band that shows the marker guides the others.
SEARCH_ORDER = ("NIR", "R", "RE", "G")
# Panel shots at most this far apart belong to one hover over the panel. Our two shots of one
# hover on June 3 lie 35 seconds apart; the next shot of a day comes at least 8 minutes later.
HOVER_GAP_S = 120

SCHEMA = 1
FACTORS_NAME = "odm-reflectance-factors.json"
FACTORS_ENV = "IHV_REFLECTANCE_FACTORS"
REVIEW_NAME = "odm-home-shot-review.json"
DAY_SHOTS_NAME = "odm-day-panel-shots.json"
HELD_DIR = "images/home-shots"
SAVED_CACHE_NAME = "images.before-home-shots.json"

_BAND_FILE = re.compile(r"_MS_(G|R|RE|NIR)(?:_point\d+)?\.TIF$", re.IGNORECASE)
_RGB_FILE = re.compile(r"_D(?:_point\d+)?\.JPG$", re.IGNORECASE)
_STEM = re.compile(r"DJI_\d{14}_\d{4}")
_HEIGHT = re.compile(rb'drone-dji:RelativeAltitude="([-+0-9.eE]+)"')

Spot = dict[str, Any]
BandReader = Callable[[Path], tuple[np.ndarray, np.ndarray]]


def band_of(name: str) -> str | None:
    """Return the band of an M3M band file name, or None for another file."""

    hit = _BAND_FILE.search(name)
    return hit.group(1).upper() if hit else None


def relative_altitude(path: Path) -> float | None:
    """Return the height above takeoff in metres from the DJI XMP of an image, or None."""

    hit = _HEIGHT.search(path.read_bytes())
    if not hit:
        return None
    value = float(hit.group(1))
    return value if math.isfinite(value) else None


def stem_time(stem: str) -> int:
    """Return the capture time of a DJI capture name in whole seconds.

    The name holds the camera clock. The seconds read that clock as UTC, so the date of
    ``time.gmtime`` of the result is the camera date.
    """

    return calendar.timegm(time.strptime(stem[4:18], "%Y%m%d%H%M%S"))


def stretch(values: np.ndarray, low: float = 1.0, high: float = 99.8) -> np.ndarray:
    """Return an 8-bit image that spans the low to high percentile of values."""

    lo, hi = np.percentile(values, [low, high])
    scaled = (values.astype("float32") - lo) / max(float(hi - lo), 1e-9)
    return (np.clip(scaled, 0.0, 1.0) * 255.0).astype("uint8")


def detect_marker(gray: np.ndarray) -> np.ndarray | None:
    """Return the four corners of marker 63 in an 8-bit image, or None.

    The detector tries the image at each of :data:`DETECTION_SCALES`, because the marker of a
    shot from 10 m is only about 15 pixels wide in a band frame.
    """

    import cv2  # The repository side reads factor tables without OpenCV.

    aruco = cv2.aruco
    parameters = aruco.DetectorParameters()
    parameters.adaptiveThreshWinSizeMax = 53
    parameters.minMarkerPerimeterRate = MIN_MARKER_PERIMETER_RATE
    detector = aruco.ArucoDetector(
        aruco.getPredefinedDictionary(aruco.DICT_6X6_250), parameters
    )
    for scale in DETECTION_SCALES:
        image = (
            gray
            if scale == 1
            else cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        )
        corners, ids, _ = detector.detectMarkers(image)
        if ids is None:
            continue
        found = [int(value) for value in ids.ravel()]
        if PANEL["aruco_id"] in found:
            index = found.index(int(PANEL["aruco_id"]))
            return np.asarray(corners[index], dtype="float64").reshape(4, 2) / scale
    return None


def find_marker(dn: np.ndarray, guess: Sequence[float] | None = None) -> np.ndarray | None:
    """Return the marker corners in a band image, searching near a guess first.

    Args:
        dn: Band image in digital numbers.
        guess: Expected marker centre ``(x, y)`` in band pixels, or None.

    Returns:
        The four corners in band pixels, or None.
    """

    if guess is not None:
        x, y = int(guess[0]), int(guess[1])
        x0, y0 = max(0, x - GUESS_HALF_WIDTH), max(0, y - GUESS_HALF_WIDTH)
        crop = dn[y0 : y + GUESS_HALF_WIDTH, x0 : x + GUESS_HALF_WIDTH]
        if crop.size:
            corners = detect_marker(stretch(crop, 1.0, 99.9))
            if corners is not None:
                return corners + [x0, y0]
    return detect_marker(stretch(dn))


def rgb_to_band(
    point: Sequence[float], rgb_shape: Sequence[int], band_shape: Sequence[int]
) -> tuple[float, float]:
    """Return the band-frame position of a point of the RGB frame, from our survey mapping."""

    return (
        band_shape[1] / 2 + RGB_TO_BAND_SCALE * (point[0] - rgb_shape[1] / 2),
        band_shape[0] / 2
        + RGB_TO_BAND_SCALE * (point[1] - rgb_shape[0] / 2)
        + RGB_TO_BAND_ROW_SHIFT,
    )


def panel_spot(reflectance: np.ndarray, dn: np.ndarray, corners: np.ndarray) -> Spot | None:
    """Return the flattest panel spot below the marker, or None when no spot has pixels.

    Args:
        reflectance: Band image after ODM's radiometric calibration.
        dn: The same band in digital numbers, for the saturation count.
        corners: Marker corners in the order of OpenCV: top left, top right, bottom right,
            bottom left, in the frame of the marker.

    Returns:
        The step ``k`` in marker widths, the pixel count ``n``, the median ``value``, the
        spread ``cv``, the ``saturated`` fraction, and the marker ``side`` in pixels.
    """

    side = float(np.linalg.norm(corners[0] - corners[1]))
    centre = corners.mean(axis=0)
    down = corners[3] - corners[0]
    length = float(np.linalg.norm(down))
    if side <= 0 or length <= 0:
        return None
    down = down / length
    radius = SPOT_RADIUS * side
    height, width = reflectance.shape[:2]
    best: Spot | None = None
    for step in SPOT_STEPS:
        qx, qy = centre + step * side * down
        x0, x1 = max(0, math.floor(qx - radius)), min(width, math.ceil(qx + radius) + 1)
        y0, y1 = max(0, math.floor(qy - radius)), min(height, math.ceil(qy + radius) + 1)
        if x0 >= x1 or y0 >= y1:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        mask = np.hypot(xx - qx, yy - qy) <= radius
        count = int(mask.sum())
        if count < MIN_PANEL_PIXELS:
            continue
        values = reflectance[y0:y1, x0:x1][mask].astype("float64")
        mean = float(values.mean())
        spread = float(values.std() / mean) if mean > 0 else math.inf
        if best is None or spread < best["cv"]:
            best = {
                "k": round(step, 1),
                "n": count,
                "value": float(np.median(values)),
                "cv": round(spread, 4),
                "saturated": float((dn[y0:y1, x0:x1][mask] >= SATURATED_DN).mean()),
                "side": round(side, 1),
            }
    return best


def band_result(band: str, spot: Spot | None) -> dict[str, Any]:
    """Return the factor of one band of one shot and the reasons it fails the rule, if any."""

    if spot is None:
        return {"factor": None, "reasons": ["no_panel_spot"]}
    reasons = []
    value = float(spot["value"])
    factor = REFLECTANCE[band] / value if value > 0 else None
    if int(spot["n"]) < MIN_PANEL_PIXELS:
        reasons.append("few_pixels")
    if float(spot["cv"]) > MAX_PANEL_CV:
        reasons.append("spread")
    if float(spot.get("saturated") or 0.0) > 0:
        reasons.append("saturated")
    if factor is None:
        reasons.append("dark")
    else:
        low, high = PLAUSIBLE_RATIO
        if not low * MEDIAN_FACTORS[band] <= factor <= high * MEDIAN_FACTORS[band]:
            reasons.append("implausible")
    return {
        **spot,
        "factor": None if factor is None else round(factor, 4),
        "reasons": reasons,
    }


def shot_record(stem: str, height_m: float | None, spots: Mapping[str, Spot | None]) -> dict:
    """Return the panel review of one home shot.

    Args:
        stem: Capture name of the shot.
        height_m: Height above takeoff, or None when the tags have none.
        spots: Panel spot of each measured band. A shot outside the height range has none.

    Returns:
        The shot with its ``panel`` tag, its reasons, and the result of each measured band.
    """

    reasons = []
    if height_m is None:
        reasons.append("no_height")
    elif not HEIGHT_RANGE_M[0] <= height_m <= HEIGHT_RANGE_M[1]:
        reasons.append("height")
    bands = {} if reasons else {band: band_result(band, spots.get(band)) for band in BANDS}
    if not reasons and all(result["reasons"] for result in bands.values()):
        reasons.append("no_usable_band")
    return {
        "stem": stem,
        "height_m": None if height_m is None else round(height_m, 2),
        "panel": not reasons,
        "reasons": reasons,
        "bands": bands,
    }


def flight_record(flight: Mapping[str, Any], shots: Sequence[Mapping[str, Any]]) -> dict:
    """Return the factors of one flight from the panel review of its home shots.

    Args:
        flight: The ``flight`` index, the ``first`` and ``last`` capture, and the capture count
            ``captures``.
        shots: Records of :func:`shot_record` for the home shots of the flight.

    Returns:
        The flight with its ``factors``, its ``method`` and the method of each band, its
        panel shots, and the ``spread`` of each panel band.
    """

    panel_shots = [shot for shot in shots if shot["panel"]]
    factors: dict[str, float] = {}
    band_methods: dict[str, str] = {}
    spread: dict[str, dict[str, Any]] = {}
    for band in BANDS:
        results = [
            shot["bands"][band] for shot in panel_shots if not shot["bands"][band]["reasons"]
        ]
        if not results:
            factors[band] = MEDIAN_FACTORS[band]
            band_methods[band] = "median"
            continue
        values = [float(result["factor"]) for result in results]
        middle = statistics.median(values)
        factors[band] = round(middle, 4)
        band_methods[band] = "panel"
        spread[band] = {
            "shots": len(values),
            "panel_cv": max(float(result["cv"]) for result in results),
            "between_shots": round((max(values) - min(values)) / middle, 4),
        }
    return {
        **dict(flight),
        "method": "panel" if panel_shots else "median",
        "factors": factors,
        "band_methods": band_methods,
        "panel_shots": [shot["stem"] for shot in panel_shots],
        "spread": spread,
        "shots": list(shots),
    }


def flight_time(flight: Mapping[str, Any]) -> int | None:
    """Return the middle of a flight from its first and last capture, or None without them."""

    first, last = flight.get("first"), flight.get("last")
    if not (first and last and _STEM.fullmatch(str(first)) and _STEM.fullmatch(str(last))):
        return None
    return (stem_time(str(first)) + stem_time(str(last))) // 2


def _hovers(at: int, shots: Iterable[Mapping[str, Any]]) -> list[list[tuple[int, Any]]]:
    """Return the panel shots of the camera date of a time, grouped into hovers by time."""

    day = time.gmtime(at)[:3]
    timed = sorted(
        (
            (stem_time(str(shot["stem"])), shot)
            for shot in shots
            if shot["panel"] and time.gmtime(stem_time(str(shot["stem"])))[:3] == day
        ),
        key=lambda item: item[0],
    )
    hovers: list[list[tuple[int, Any]]] = []
    for item in timed:
        if hovers and item[0] - hovers[-1][-1][0] <= HOVER_GAP_S:
            hovers[-1].append(item)
        else:
            hovers.append([item])
    return hovers


def day_factors(at: int, shots: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return the factor of each band at a time, from the panel shots of its camera date.

    Panel shots at most :data:`HOVER_GAP_S` apart form one hover. In each band, a hover takes
    the median time and the median factor of its shots that pass that band. The band takes the
    line between the last hover at or before the time and the first hover after it. A time
    before the first hover or after the last takes the nearest hover.

    Args:
        at: Time in the seconds of :func:`stem_time`.
        shots: Records of :func:`shot_record`. Only panel shots of the same date count.

    Returns:
        The ``factor`` and the ``shots`` that give it, for each band that a hover gives.
    """

    result: dict[str, dict[str, Any]] = {}
    hovers = _hovers(at, shots)
    for band in BANDS:
        points = []
        for hover in hovers:
            passing = [
                (when, shot) for when, shot in hover if not shot["bands"][band]["reasons"]
            ]
            if passing:
                points.append(
                    (
                        statistics.median(when for when, _ in passing),
                        statistics.median(
                            float(shot["bands"][band]["factor"]) for _, shot in passing
                        ),
                        [str(shot["stem"]) for _, shot in passing],
                    )
                )
        if not points:
            continue
        before = [point for point in points if point[0] <= at]
        after = [point for point in points if point[0] > at]
        if before and after:
            (start, low, first), (end, high, last) = before[-1], after[0]
            factor = low + (high - low) * (at - start) / (end - start)
            stems = first + last
        else:
            _, factor, stems = min(points, key=lambda point: abs(point[0] - at))
        result[band] = {"factor": round(factor, 4), "shots": stems}
    return result


def fill_from_day(
    flight: Mapping[str, Any], at: int | None, shots: Iterable[Mapping[str, Any]]
) -> dict[str, Any]:
    """Return a flight whose bands of the survey median take the factors of its day.

    Args:
        flight: Record of :func:`flight_record`.
        at: Middle of the flight from :func:`flight_time`, or None, which keeps the flight.
        shots: Panel shots that can fill a band, as :func:`day_factors` takes them.

    Returns:
        The flight with method ``day`` in each filled band, the ``day_shots`` of each such
        band, and method ``day`` for a flight without its own panel shot.
    """

    if at is None:
        return dict(flight)
    day = day_factors(at, shots)
    filled = {
        band: day[band]
        for band in BANDS
        if flight["band_methods"][band] == "median" and band in day
    }
    if not filled:
        return dict(flight)
    return {
        **flight,
        "method": "panel" if flight["method"] == "panel" else "day",
        "factors": {**flight["factors"], **{band: v["factor"] for band, v in filled.items()}},
        "band_methods": {**flight["band_methods"], **dict.fromkeys(filled, "day")},
        "day_shots": {band: value["shots"] for band, value in filled.items()},
    }


def rule() -> dict[str, Any]:
    """Return the settings of the rule, for each record that the rule makes."""

    return {
        "height_m": list(HEIGHT_RANGE_M),
        "min_panel_pixels": MIN_PANEL_PIXELS,
        "max_panel_cv": MAX_PANEL_CV,
        "saturated_dn": SATURATED_DN,
        "plausible_ratio": list(PLAUSIBLE_RATIO),
        "spot_steps": list(SPOT_STEPS),
        "spot_radius": SPOT_RADIUS,
        "median_factors": dict(MEDIAN_FACTORS),
        "hover_gap_s": HOVER_GAP_S,
        "radiometric_calibration": "camera",
    }


def factor_record(
    review: Mapping[str, Any],
    photos: Iterable[Mapping[str, Any]],
    shots: Mapping[str, Mapping[str, Any]],
    day_shots: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Return the factor file of a set: each flight with its factors, and each photo's flight.

    Args:
        review: ``odm-home-shot-review.json``, with the ``flight_ranges`` of the set and the
            ``flight`` of each home shot.
        photos: Every photo of the set, home shots included.
        shots: Records of :func:`shot_record` by home-shot stem.
        day_shots: Records of :func:`shot_record` of our survey. With the panel shots of the
            set, they fill the bands that a flight's own panel shots do not give. A survey
            shot that the set holds counts once, as the set measures it.

    Returns:
        The record that :mod:`ihv_reflectance` reads in ODM. A photo without a DJI capture
        name, or outside each flight range, goes to one more flight with the medians.
    """

    if "flight_ranges" not in review:
        raise ValueError("the home-shot review has no flight_ranges")
    ranges = sorted(review["flight_ranges"], key=lambda item: int(item["flight"]))
    if [int(item["flight"]) for item in ranges] != list(range(len(ranges))):
        raise ValueError("the home-shot review has no complete flight_ranges")
    by_flight: dict[int, list[Mapping[str, Any]]] = {}
    for home_shot in review.get("home_shots") or []:
        stem = str(home_shot["stem"])
        by_flight.setdefault(int(home_shot["flight"]), []).append(
            shots.get(stem) or shot_record(stem, None, {})
        )
    pool = [record for record in shots.values() if record["panel"]]
    pool += [shot for shot in day_shots if str(shot["stem"]) not in shots]
    flights = [
        fill_from_day(
            flight_record(item, by_flight.get(int(item["flight"]), [])),
            flight_time(item),
            pool,
        )
        for item in ranges
    ]
    assignment: dict[str, int] = {}
    unassigned: list[str] = []
    for photo in photos:
        name = str(photo.get("filename") or "")
        hit = _STEM.search(name)
        capture = hit.group(0) if hit else None
        index = next(
            (
                int(item["flight"])
                for item in ranges
                if capture is not None and str(item["first"]) <= capture <= str(item["last"])
            ),
            None,
        )
        if index is None:
            unassigned.append(name)
        else:
            assignment[name] = index
    if unassigned:
        extra = len(flights)
        flights.append(
            flight_record(
                {
                    "flight": extra,
                    "first": None,
                    "last": None,
                    "captures": 0,
                    "note": "photos without a flight range",
                },
                [],
            )
        )
        assignment.update({name: extra for name in unassigned})
    return {
        "schema": SCHEMA,
        "panel": dict(PANEL),
        "reflectance": dict(REFLECTANCE),
        "rule": rule(),
        "counts": {
            "flights": len(flights),
            "panel_flights": sum(flight["method"] == "panel" for flight in flights),
            "day_flights": sum(flight["method"] == "day" for flight in flights),
            "median_flights": sum(flight["method"] == "median" for flight in flights),
            "home_shots": sum(len(flight["shots"]) for flight in flights),
            "panel_shots": sum(len(flight["panel_shots"]) for flight in flights),
            "photos": len(assignment),
        },
        "flights": flights,
        "photos": dict(sorted(assignment.items())),
    }


def measure_capture(
    band_paths: Mapping[str, Path], rgb_path: Path | None, read_band: BandReader
) -> dict[str, Spot | None]:
    """Return the panel spot of each band of one capture, or None where no marker shows.

    Args:
        band_paths: Band file of each band.
        rgb_path: RGB frame of the capture, or None.
        read_band: Returns the digital numbers and the reflectance of a band file.

    Returns:
        The spot of each band in :data:`BANDS`.
    """

    import cv2

    rgb_marker: tuple[tuple[float, float], tuple[int, ...]] | None = None
    if rgb_path is not None:
        rgb = cv2.imread(str(rgb_path), cv2.IMREAD_GRAYSCALE)
        corners = None if rgb is None else detect_marker(rgb)
        if rgb is not None and corners is not None:
            centre = corners.mean(axis=0)
            rgb_marker = ((float(centre[0]), float(centre[1])), rgb.shape)
    guess: tuple[float, float] | None = None
    spots: dict[str, Spot | None] = {band: None for band in BANDS}
    for band in SEARCH_ORDER:
        if band not in band_paths:
            continue
        dn, reflectance = read_band(band_paths[band])
        band_guess = guess
        if band_guess is None and rgb_marker is not None:
            band_guess = rgb_to_band(rgb_marker[0], rgb_marker[1], dn.shape)
        corners = find_marker(dn, band_guess)
        if corners is None:
            continue
        centre = corners.mean(axis=0)
        guess = (float(centre[0]), float(centre[1]))
        spots[band] = panel_spot(reflectance, dn, corners)
    return spots


def odm_band_reader() -> BandReader:
    """Return a reader that calibrates a band file with ODM's own code, without our factor."""

    import cv2

    if "/code" not in sys.path:
        sys.path.insert(0, "/code")
    from opendm import multispectral
    from opendm.photo import ODM_Photo

    def read(path: Path) -> tuple[np.ndarray, np.ndarray]:
        photo = ODM_Photo(str(path))
        dn = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if dn is None or dn.ndim != 2:
            raise ValueError(f"{path.name} is not a one-band image")
        reflectance = multispectral.dn_to_reflectance(
            photo, dn[:, :, None].copy(), use_sun_sensor=False
        )[:, :, 0]
        return dn, reflectance

    return read


def review_home_shots(
    workdir: Path, review: Mapping[str, Any], read_band: BandReader
) -> dict[str, dict[str, Any]]:
    """Return the panel review of each held home shot of a workspace, by stem."""

    held = workdir / HELD_DIR
    records: dict[str, dict[str, Any]] = {}
    for home_shot in review.get("home_shots") or []:
        stem = str(home_shot["stem"])
        names = [str(name) for name in home_shot.get("images") or []]
        band_paths = {band: held / name for name in names if (band := band_of(name))}
        rgb_name = next((name for name in names if _RGB_FILE.search(name)), None)
        heights = [relative_altitude(path) for path in band_paths.values()]
        height = next((value for value in heights if value is not None), None)
        record = shot_record(stem, height, {})
        if record["reasons"] in ([], ["no_usable_band"]):
            spots = measure_capture(
                band_paths, held / rgb_name if rgb_name else None, read_band
            )
            record = shot_record(stem, height, spots)
        records[stem] = record
    return records


def read_day_shots(workdir: Path) -> list[dict[str, Any]]:
    """Return the review of each survey shot in the workspace, or none without the file.

    The file holds the ``shots`` of ``ingestion/config/reflectance_panel_survey.json``: the
    stem, the height, and the panel spot of each band.
    """

    path = workdir / DAY_SHOTS_NAME
    if not path.is_file():
        return []
    return [
        shot_record(str(shot["stem"]), float(shot["height_m"]), dict(shot["bands"]))
        for shot in json.loads(path.read_text(encoding="utf-8"))
    ]


def write_factors(workdir: Path, read_band: BandReader | None = None) -> dict[str, Any]:
    """Write the factor file of a workspace and tag the panel shots of its home-shot review.

    Args:
        workdir: ODM project folder after the home-shot step.
        read_band: Band reader, by default ODM's own calibration.

    Returns:
        The factor record.

    Raises:
        SystemExit: If the workspace has no home-shot review.
    """

    os.environ.pop(FACTORS_ENV, None)
    review_path = workdir / REVIEW_NAME
    if not review_path.is_file():
        raise SystemExit(f"The reflectance step needs {REVIEW_NAME} of the home-shot step")
    review = json.loads(review_path.read_text(encoding="utf-8"))
    saved = workdir / SAVED_CACHE_NAME
    photos = json.loads((saved if saved.is_file() else workdir / "images.json").read_text())
    shots = review_home_shots(workdir, review, read_band or odm_band_reader())
    record = factor_record(review, photos, shots, read_day_shots(workdir))
    (workdir / FACTORS_NAME).write_text(
        json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    for home_shot in review.get("home_shots") or []:
        home_shot["panel"] = bool(shots[str(home_shot["stem"])]["panel"])
    review["panel_shot_count"] = record["counts"]["panel_shots"]
    review_path.write_text(
        json.dumps(review, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return record


def main(argv: Sequence[str]) -> int:
    """Run the step on ``WORKDIR`` and print one line for each flight."""

    if len(argv) != 1:
        raise SystemExit("usage: panel_factors.py WORKDIR")
    record = write_factors(Path(argv[0]))
    for flight in record["flights"]:
        factors = " ".join(f"{band} {flight['factors'][band]:.3f}" for band in BANDS)
        print(
            f"Reflectance factors of flight {flight['flight']} ({flight['first']} to "
            f"{flight['last']}): {flight['method']}, {factors}. "
            f"{len(flight['panel_shots'])} of {len(flight['shots'])} home shots show the panel"
            + (
                f", the day gives {' '.join(flight['day_shots'])}"
                if flight.get("day_shots")
                else ""
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
