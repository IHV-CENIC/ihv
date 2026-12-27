"""The survey factor table, its medians, the leave-one-out check, and the flight match."""

from __future__ import annotations

import pytest

from ingestion.odm.direct import reflectance_table as table
from ingestion.odm.image import panel_factors

# The version 2 factors of our December 22 survey, from its factors-v2.json, for the flights
# that the December 26 search gave no new shot.
SURVEY_V2 = {
    "BLOCKS/B-North/2026-06-05/m3m/DJI_202606051222_002": (5.969, 5.692, 5.029, 4.429),
    "UGCS/Big-2/2026-05-27/m3m/DJI_202605271338_003": (5.201, 5.041, 4.394, 4.065),
    "UGCS/Big-3/2026-05-27/m3m/DJI_202605271438_005": (5.414, 5.238, 4.932, 4.297),
    "UGCS/Big-4/2026-05-27/m3m/DJI_202605271502_006": (5.706, 5.477, 4.914, 4.468),
}
# The factors of the flights of the December 26 measurement. Cd takes the mean of its shots
# 0001 and 0002 where both give a band. None is a band without the marker.
DECEMBER_26 = {
    "BLOCKS/Cd/2025-12-17/m3m/DJI_202512171148_011": (5.464, 5.406, 4.813, 4.088),
    "BLOCKS/F/2026-06-05/m3m/DJI_202606051257_004": (5.520, 5.524, 4.790, 4.345),
    "BLOCKS/F/2026-06-05/m3m/DJI_202606051315_005": (5.501, 5.475, 4.816, 4.160),
    "UGCS/Big-2/2026-05-27/m3m/DJI_202605271323_002": (None, 5.212, None, None),
}


def test_the_survey_medians_are_the_medians_of_the_rule() -> None:
    """The image keeps the medians as constants; they must equal the tracked survey."""
    survey = table.load_survey()
    assert table.shot_medians(table.survey_shots(survey)) == panel_factors.MEDIAN_FACTORS


def test_the_rule_gives_the_survey_factors_and_drops_the_ground_shot() -> None:
    """Each flight above 2 m keeps its survey factors; the ground shot takes the medians."""
    flights = {f["flight"]: f for f in table.survey_flights(table.load_survey())}
    for name, factors in SURVEY_V2.items():
        found = tuple(flights[name]["factors"][band] for band in panel_factors.BANDS)
        assert found == pytest.approx(factors, abs=2e-3)
    for name, factors in DECEMBER_26.items():
        for band, factor in zip(panel_factors.BANDS, factors, strict=True):
            if factor is None:
                assert flights[name]["band_methods"][band] == "median"
                assert flights[name]["factors"][band] == panel_factors.MEDIAN_FACTORS[band]
            else:
                assert flights[name]["factors"][band] == pytest.approx(factor, abs=2e-3)
    ground = flights["BLOCKS/B-North/2026-06-26/m3m/DJI_202606261337_008"]
    assert ground["method"] == "median" and ground["shots"][0]["reasons"] == ["height"]
    h4 = flights["BLOCKS/H4/2026-06-03/m3m/DJI_202606031418_006"]
    assert len(h4["panel_shots"]) == 2 and h4["spread"]["NIR"]["between_shots"] < 0.03


def test_leave_one_out_covers_each_panel_flight() -> None:
    """Eleven flights have a panel; the medians of the others stay within 15% of each."""
    result = table.leave_one_out(table.load_survey())
    assert len(result["flights"]) == 11
    for band in panel_factors.BANDS:
        assert result["summary"][band]["flights"] == (11 if band == "R" else 10)
        assert result["summary"][band]["max_abs"] < 0.15
    assert result["summary"]["ndvi_max_abs"] < 0.05


def test_leave_one_out_gives_no_ndvi_error_without_a_panel_nir_and_red() -> None:
    """A flight whose panel gives red alone has a red error and no NDVI error."""
    rows = {row["flight"]: row for row in table.leave_one_out(table.load_survey())["flights"]}
    red_only = rows["UGCS/Big-2/2026-05-27/m3m/DJI_202605271323_002"]
    assert set(red_only["errors"]) == {"R"} and red_only["ndvi_errors"] == {}


def test_ndvi_with_equal_errors_does_not_move() -> None:
    """A common error of NIR and red keeps NDVI; a higher NIR factor raises it."""
    assert table.ndvi_with(0.6, 0.1, 0.1) == pytest.approx(0.6)
    assert table.ndvi_with(0.6, 0.1, 0.0) > 0.6


def _photos(*stems: str) -> list[dict[str, str]]:
    return [{"filename": f"{stem}_MS_G.TIF"} for stem in stems]


def test_a_map_matches_its_survey_flight_by_stem_then_by_time() -> None:
    """A panel shot in the photo list wins; else a shot within the flight gap; else none."""
    flights = table.survey_flights(table.load_survey())
    flight, how = table.match_flight(
        _photos("DJI_20260527144150_0001", "DJI_20260527144400_0002"), flights
    )
    assert how == "stem" and flight is not None and flight["flight"].startswith("UGCS/Big-3")
    flight, how = table.match_flight(
        _photos("DJI_20260527144500_0003", "DJI_20260527145400_0300"), flights
    )
    assert how == "time" and flight is not None and flight["flight"].startswith("UGCS/Big-3")
    assert table.match_flight(_photos("DJI_20260801120000_0001"), flights) == (None, "none")


def test_a_map_on_a_panel_day_without_its_own_panel_takes_the_line_of_its_day() -> None:
    """Big 2 of May 27 at 13:40:50 and Big 3 at 14:41:50 frame a map from 14:00 to 14:20."""
    flights = table.survey_flights(table.load_survey())
    flight, how = table.match_flight(
        _photos(
            *(f"DJI_2026052714{minute:02d}00_{minute + 100:04d}" for minute in range(0, 21, 5))
        ),
        flights,
    )
    assert how == "day" and flight is not None and flight["method"] == "day"
    assert set(flight["band_methods"].values()) == {"day"}
    # 14:10:00 lies 1750 of the 3660 seconds from 13:40:50 to 14:41:50.
    assert flight["factors"]["G"] == pytest.approx(5.2015 + 0.2128 * 1750 / 3660, abs=1e-3)
    assert flight["day_shots"]["G"] == ["DJI_20260527134050_0001", "DJI_20260527144150_0001"]
    # Before the first shot of the day, red takes the red-only shot at 13:28:46.
    flight, how = table.match_flight(
        _photos("DJI_20260527125400_0001", "DJI_20260527130200_0200"), flights
    )
    assert how == "day" and flight is not None
    assert flight["factors"]["R"] == pytest.approx(5.2124, abs=1e-3)
    assert flight["factors"]["G"] == pytest.approx(5.2015, abs=1e-3)


def test_a_map_of_flights_that_take_the_same_factors_scales_once() -> None:
    """Flights of days without a panel shot, or after the last hover of one day, agree."""
    flights = table.survey_flights(table.load_survey())
    two_days = _photos("DJI_20260801120000_0001", "DJI_20260802120000_0001")
    assert table.match_flight(two_days, flights) == (None, "none")
    after = _photos("DJI_20251217150000_0001", "DJI_20251217160000_0001")
    flight, how = table.match_flight(after, flights)
    assert how == "day" and flight is not None
    assert flight["factors"] == {"G": 5.6217, "R": 5.4058, "RE": 4.8904, "NIR": 4.1508}


def test_a_map_of_two_flights_is_refused() -> None:
    """Two flights that take different factors need a rerun, as one scale cannot serve both."""
    with pytest.raises(ValueError, match="2 flights"):
        table.match_flight(
            _photos("DJI_20260527134050_0001", "DJI_20260527144150_0001"),
            table.survey_flights(table.load_survey()),
        )
