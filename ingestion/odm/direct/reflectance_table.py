"""Build the reflectance factors of our panel survey and match them to a published map.

``ingestion/config/reflectance_panel_survey.json`` holds the panel value of each band of each
shot that showed our panel in the December 22 survey of all M3M sets, and in the December 26
search of every M3M capture for its marker. This module applies
the rule of ``ingestion/odm/image/panel_factors.py`` to those values. So the factor table of
the maps that we published before the reflectance step uses the same rule as a new ODM run.

A published map gets the factors of the survey flight whose panel shot lies in its own photo
list, or within :data:`~ingestion.odm.direct.home_shots.FLIGHT_GAP_S` seconds of its first or
last capture. A map with no such flight gets the survey medians.

``python -m ingestion.odm.direct.reflectance_table`` prints the factor table and the
leave-one-out check of the medians as JSON.
"""

from __future__ import annotations

import calendar
import json
import statistics
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ingestion.odm.direct import home_shots
from ingestion.odm.image import panel_factors

NDVI_LEVELS = (0.3, 0.6, 0.8)
SURVEY = Path(__file__).resolve().parents[3] / "ingestion/config/reflectance_panel_survey.json"


def load_survey(path: Path = SURVEY) -> dict[str, Any]:
    """Return the tracked panel survey."""

    return json.loads(path.read_text(encoding="utf-8"))


def stem_time(stem: str) -> int:
    """Return the capture time of a DJI capture name in whole seconds."""

    return calendar.timegm(time.strptime(stem[4:18], "%Y%m%d%H%M%S"))


def survey_shots(survey: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return the panel review of each survey shot, with its set and capture time."""

    shots = []
    for shot in survey["shots"]:
        record = panel_factors.shot_record(
            str(shot["stem"]), float(shot["height_m"]), dict(shot["bands"])
        )
        shots.append({**record, "set": shot["set"], "time": stem_time(str(shot["stem"]))})
    return shots


def survey_flights(survey: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return the factors of each survey flight, one flight for each set folder."""

    by_set: dict[str, list[dict[str, Any]]] = {}
    for shot in survey_shots(survey):
        by_set.setdefault(str(shot["set"]), []).append(shot)
    return [
        panel_factors.flight_record(
            {
                "flight": name,
                "first": shots[0]["stem"],
                "last": shots[-1]["stem"],
                "captures": None,
            },
            shots,
        )
        for name, shots in sorted(by_set.items())
    ]


def shot_medians(shots: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """Return the median factor of each band over the panel shots, to 2 decimals.

    The survey medians count each panel shot once, so a flight with two panel shots counts
    twice. :data:`~ingestion.odm.image.panel_factors.MEDIAN_FACTORS` holds this value.
    """

    medians = {}
    for band in panel_factors.BANDS:
        values = [
            float(shot["bands"][band]["factor"])
            for shot in shots
            if shot["panel"] and not shot["bands"][band]["reasons"]
        ]
        medians[band] = round(statistics.median(values), 2)
    return medians


def ndvi_with(ndvi: float, nir_error: float, red_error: float) -> float:
    """Return the NDVI of a pixel when its NIR and red factors are off by these fractions."""

    ratio = (1.0 + ndvi) / (1.0 - ndvi) * (1.0 + nir_error) / (1.0 + red_error)
    return (ratio - 1.0) / (ratio + 1.0)


def leave_one_out(survey: Mapping[str, Any]) -> dict[str, Any]:
    """Return the error of the medians for each survey flight with a panel.

    For each such flight, the medians come from the panel shots of the other flights. The
    error of a band is that median over the flight's own factor, minus 1, for each band that
    the flight's panel gives. The NDVI error is the change that those NIR and red errors give a
    pixel at each of :data:`NDVI_LEVELS`, for a flight whose panel gives both bands.
    """

    shots = survey_shots(survey)
    flights = [flight for flight in survey_flights(survey) if flight["method"] == "panel"]
    rows: list[dict[str, Any]] = []
    for flight in flights:
        others = [shot for shot in shots if shot["set"] != flight["flight"]]
        medians = shot_medians(others)
        errors = {
            band: round(medians[band] / flight["factors"][band] - 1.0, 4)
            for band in panel_factors.BANDS
            if flight["band_methods"][band] == "panel"
        }
        rows.append(
            {
                "flight": flight["flight"],
                "medians": medians,
                "errors": errors,
                "ndvi_errors": (
                    {
                        str(ndvi): round(ndvi_with(ndvi, errors["NIR"], errors["R"]) - ndvi, 4)
                        for ndvi in NDVI_LEVELS
                    }
                    if {"NIR", "R"} <= errors.keys()
                    else {}
                ),
            }
        )
    summary: dict[str, Any] = {
        "ndvi_max_abs": round(
            max(abs(value) for row in rows for value in row["ndvi_errors"].values()), 4
        )
    }
    for band in panel_factors.BANDS:
        band_errors = [float(row["errors"][band]) for row in rows if band in row["errors"]]
        summary[band] = {
            "flights": len(band_errors),
            "max_abs": round(max(abs(value) for value in band_errors), 4),
            "rms": round(
                (sum(value * value for value in band_errors) / len(band_errors)) ** 0.5, 4
            ),
        }
    return {"flights": rows, "summary": summary}


def match_flight(
    photos: Sequence[Mapping[str, Any]], flights: Sequence[Mapping[str, Any]]
) -> tuple[dict[str, Any] | None, str]:
    """Return the survey flight of the one flight of a map, and how it matched.

    Args:
        photos: The photo list of the map's ODM output, ``images.json``.
        flights: Survey flights of :func:`survey_flights`.

    Returns:
        The flight and ``stem`` when a panel shot of it is in the photo list. Else the nearest
        flight and ``time`` when its shots lie within the flight gap of the map's captures.
        Else None and ``none``.

    Raises:
        ValueError: If the photo list holds no capture, or captures of more than one flight.
    """

    captures = home_shots.captures_from_photos(photos)
    split = home_shots.split_flights(captures)
    if len(split) != 1:
        raise ValueError(f"the map holds {len(split)} flights, but post-ODM scaling needs one")
    stems = {capture.stem for capture in split[0]}
    for flight in flights:
        if any(shot["stem"] in stems for shot in flight["shots"]):
            return dict(flight), "stem"
    start, end = split[0][0].time, split[0][-1].time
    near = []
    for flight in flights:
        gaps = [
            max(start - shot["time"], shot["time"] - end, 0)
            for shot in flight["shots"]
            if start - home_shots.FLIGHT_GAP_S <= shot["time"] <= end + home_shots.FLIGHT_GAP_S
        ]
        if gaps:
            near.append((min(gaps), str(flight["flight"]), flight))
    if near:
        return dict(min(near, key=lambda item: item[:2])[2]), "time"
    return None, "none"


def median_flight() -> dict[str, Any]:
    """Return the factors of a flight without a panel shot."""

    return panel_factors.flight_record(
        {"flight": None, "first": None, "last": None, "captures": None}, []
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Print the survey factor table and the leave-one-out check."""

    del argv
    survey = load_survey()
    flights = survey_flights(survey)
    print(
        json.dumps(
            {
                "rule": panel_factors.rule(),
                "medians_of_panel_shots": shot_medians(survey_shots(survey)),
                "flights": [
                    {
                        key: flight[key]
                        for key in (
                            "flight",
                            "method",
                            "factors",
                            "band_methods",
                            "panel_shots",
                        )
                    }
                    | {"spread": flight["spread"]}
                    for flight in flights
                ],
                "leave_one_out": leave_one_out(survey),
            },
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
