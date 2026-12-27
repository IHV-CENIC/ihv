"""Build the reflectance factors of our panel survey and match them to a published map.

``ingestion/config/reflectance_panel_survey.json`` holds the panel value of each band of each
shot that showed our panel in the December 22 survey of all M3M sets, and in the December 26
search of every M3M capture for its marker. This module applies
the rule of ``ingestion/odm/image/panel_factors.py`` to those values. So the factor table of
the maps that we published before the reflectance step uses the same rule as a new ODM run.

A published map gets the factors of the survey flight whose panel shot lies in its own photo
list, or within :data:`~ingestion.odm.direct.home_shots.FLIGHT_GAP_S` seconds of its first or
last capture. A map with no such flight takes the panel shots of its camera date, as
:func:`~ingestion.odm.image.panel_factors.day_factors` gives them at the middle of the map's
flight. A band that neither gives takes the survey median.

``python -m ingestion.odm.direct.reflectance_table`` prints the factor table and the
leave-one-out check of the medians as JSON.
"""

from __future__ import annotations

import json
import statistics
import sys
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


def survey_shots(survey: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return the panel review of each survey shot, with its set and capture time."""

    shots = []
    for shot in survey["shots"]:
        record = panel_factors.shot_record(
            str(shot["stem"]), float(shot["height_m"]), dict(shot["bands"])
        )
        shots.append(
            {**record, "set": shot["set"], "time": panel_factors.stem_time(str(shot["stem"]))}
        )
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
    """Return the survey flight of the flights of a map, and how it matched.

    Each flight of the map matches on its own. One scale serves the map when each flight takes
    the same factors, as on a day without a panel shot, where each flight takes the medians.

    Args:
        photos: The photo list of the map's ODM output, ``images.json``.
        flights: Survey flights of :func:`survey_flights`.

    Returns:
        The flight and ``stem`` when a panel shot of it is in the photo list. Else the nearest
        flight and ``time`` when its shots lie within the flight gap of the map's captures.
        Else the flight of :func:`median_flight` with the factors of its day and ``day``, when
        its camera date has a panel shot. Else None and ``none``. A band that the flight of
        ``stem`` or ``time`` lacks takes the factor of the day too. A map of several flights
        gives the match of its first flight.

    Raises:
        ValueError: If the photo list holds no capture, or flights that take different factors.
    """

    split = home_shots.split_flights(home_shots.captures_from_photos(photos))
    if not split:
        raise ValueError("the map holds no DJI capture")
    pool = [shot for flight in flights for shot in flight["shots"] if shot["panel"]]
    matches = [_match_one(captures, flights, pool) for captures in split]
    chosen = {
        tuple(sorted((flight or median_flight())["factors"].items())) for flight, _ in matches
    }
    if len(chosen) != 1:
        raise ValueError(
            f"the map holds {len(split)} flights that take different factors, so it needs a "
            "rerun"
        )
    return matches[0]


def _match_one(
    captures: Sequence[home_shots.Capture],
    flights: Sequence[Mapping[str, Any]],
    pool: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any] | None, str]:
    """Return the survey flight of one flight of a map, and how it matched."""

    stems = {capture.stem for capture in captures}
    start, end = captures[0].time, captures[-1].time
    at = panel_factors.flight_time({"first": captures[0].stem, "last": captures[-1].stem})
    for flight in flights:
        if any(shot["stem"] in stems for shot in flight["shots"]):
            return panel_factors.fill_from_day(flight, at, pool), "stem"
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
        return panel_factors.fill_from_day(
            min(near, key=lambda item: item[:2])[2], at, pool
        ), "time"
    day = panel_factors.fill_from_day(median_flight(), at, pool)
    return (day, "day") if day["method"] == "day" else (None, "none")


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
