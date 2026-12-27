"""The panel rule of ``ingestion/odm/image/panel_factors.py`` on synthetic band frames."""

from __future__ import annotations

import json
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from ingestion.odm.image import ihv_reflectance
from ingestion.odm.image import panel_factors as pf

PANEL_VALUE = {"G": 0.02, "R": 0.021, "RE": 0.022, "NIR": 0.025}


def _frame(
    panel: float, *, noise: float = 0.0, marker: int = 63, side: int = 40
) -> tuple[np.ndarray, np.ndarray]:
    """Return a 300-pixel band frame with a marker card over a grey panel, and its reflectance.

    The marker sits at (100, 100), so the panel spots 1.2 to 1.6 marker widths below it lie
    on the panel.
    """

    image = cv2.aruco.generateImageMarker(
        cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250), marker, side
    )
    dn = np.full((300, 300), 20000, dtype="uint16")
    dn[100 : 100 + side, 100 : 100 + side] = np.where(image > 0, 40000, 2000)
    rng = np.random.default_rng(3)
    reflectance = np.full(dn.shape, 0.06, dtype="float32")
    reflectance[140:220, 70:170] = panel * (1.0 + noise * rng.standard_normal((80, 100)))
    return dn, reflectance


def _spots(height_scale: float = 1.0) -> dict[str, pf.Spot | None]:
    """Return a measured spot of each band of a clean synthetic panel."""

    spots: dict[str, pf.Spot | None] = {}
    for band, value in PANEL_VALUE.items():
        dn, reflectance = _frame(value * height_scale)
        corners = pf.find_marker(dn)
        assert corners is not None
        spots[band] = pf.panel_spot(reflectance, dn, corners)
    return spots


def test_marker_and_panel_give_the_factor_of_each_band() -> None:
    """Marker 63 is found, and the flat panel below it gives reflectance over its value."""
    record = pf.shot_record("DJI_20260527134050_0001", 10.0, _spots())
    assert record["panel"] and record["reasons"] == []
    for band, value in PANEL_VALUE.items():
        result = record["bands"][band]
        assert result["reasons"] == []
        assert result["factor"] == pytest.approx(pf.REFLECTANCE[band] / value, rel=1e-4)
        assert result["n"] >= pf.MIN_PANEL_PIXELS and result["saturated"] == 0


def test_another_marker_is_not_our_panel() -> None:
    """A marker of another Sentera panel version is not marker 63."""
    dn, _ = _frame(0.02, marker=217)
    assert pf.find_marker(dn) is None


def test_a_guess_finds_a_marker_that_a_full_search_finds_too() -> None:
    """A guess near the marker searches its window first."""
    dn, _ = _frame(0.02)
    full = pf.find_marker(dn)
    near = pf.find_marker(dn, (130.0, 130.0))
    assert full is not None and near is not None
    assert np.allclose(full, near, atol=0.5)


@pytest.mark.parametrize(
    ("height", "reason"),
    [(0.001, "height"), (2.9, "height"), (15.5, "height"), (None, "no_height")],
)
def test_a_shot_outside_3_to_15_m_is_no_panel_shot(height: float | None, reason: str) -> None:
    """A ground shot reads low, and a high shot shows too small a panel."""
    record = pf.shot_record("DJI_20260626140207_0590", height, _spots())
    assert not record["panel"] and record["reasons"] == [reason] and record["bands"] == {}


def test_a_band_fails_on_spread_saturation_size_or_an_implausible_factor() -> None:
    """Each check of the rule drops the band and names its reason."""
    spot = {"k": 1.4, "n": 60, "value": 0.02, "cv": 0.03, "saturated": 0.0, "side": 15.0}
    assert pf.band_result("NIR", spot)["reasons"] == []
    assert pf.band_result("NIR", {**spot, "cv": 0.07})["reasons"] == ["spread"]
    assert pf.band_result("NIR", {**spot, "saturated": 0.01})["reasons"] == ["saturated"]
    assert pf.band_result("NIR", {**spot, "n": 12})["reasons"] == ["few_pixels"]
    assert pf.band_result("NIR", {**spot, "value": 0.05})["reasons"] == ["implausible"]
    assert pf.band_result("NIR", {**spot, "value": 0.0})["reasons"] == ["dark"]
    assert pf.band_result("NIR", None)["reasons"] == ["no_panel_spot"]


def test_a_noisy_panel_fails_the_spread_check() -> None:
    """A spot whose spread is over 6% is no panel value."""
    dn, reflectance = _frame(0.02, noise=0.2)
    corners = pf.find_marker(dn)
    assert corners is not None
    spot = pf.panel_spot(reflectance, dn, corners)
    assert spot is not None and "spread" in pf.band_result("G", spot)["reasons"]


def test_a_flight_takes_the_median_of_its_panel_shots_and_the_survey_median_elsewhere() -> (
    None
):
    """Two panel shots give their median; a band that no shot gives takes the survey median."""
    first = pf.shot_record("DJI_20260603143503_0087", 8.0, _spots())
    spots = _spots(height_scale=1.02)
    spots["G"] = None
    second = pf.shot_record("DJI_20260603143538_0088", 5.0, spots)
    ground = pf.shot_record("DJI_20260603145000_0400", 0.0, _spots())
    flight = pf.flight_record(
        {"flight": 0, "first": "a", "last": "b", "captures": 9}, [first, second, ground]
    )
    assert flight["method"] == "panel"
    assert flight["panel_shots"] == [first["stem"], second["stem"]]
    nir = [first["bands"]["NIR"]["factor"], second["bands"]["NIR"]["factor"]]
    assert flight["factors"]["NIR"] == pytest.approx(sum(nir) / 2, abs=1e-4)
    assert flight["spread"]["NIR"]["shots"] == 2
    assert flight["spread"]["NIR"]["between_shots"] == pytest.approx(0.02, abs=2e-3)
    assert flight["factors"]["G"] == first["bands"]["G"]["factor"]
    empty = pf.flight_record({"flight": 1, "first": "c", "last": "d", "captures": 3}, [ground])
    assert empty["method"] == "median" and empty["factors"] == pf.MEDIAN_FACTORS
    assert set(empty["band_methods"].values()) == {"median"}


def _review() -> dict:
    """Return a home-shot review of two flights, each with one home shot."""
    return {
        "flight_ranges": [
            {
                "flight": 0,
                "first": "DJI_20260527134050_0001",
                "last": "DJI_20260527140000_0300",
            },
            {
                "flight": 1,
                "first": "DJI_20260527144150_0001",
                "last": "DJI_20260527150000_0200",
            },
        ],
        "home_shots": [
            {
                "stem": "DJI_20260527134050_0001",
                "flight": 0,
                "images": [f"DJI_20260527134050_0001_MS_{b}.TIF" for b in pf.BANDS],
            },
            {
                "stem": "DJI_20260527144150_0001",
                "flight": 1,
                "images": [f"DJI_20260527144150_0001_MS_{b}.TIF" for b in pf.BANDS],
            },
        ],
    }


def test_each_photo_gets_its_flight_and_a_photo_outside_the_ranges_gets_the_medians() -> None:
    """The ranges of the review assign each photo; others form one more flight of medians."""
    photos = [
        {"filename": "DJI_20260527135500_0100_MS_G.TIF"},
        {"filename": "DJI_20260527145500_0100_MS_NIR.TIF"},
        {"filename": "IMG_0001_1.tif"},
    ]
    shots = {
        "DJI_20260527134050_0001": pf.shot_record("DJI_20260527134050_0001", 10.0, _spots()),
        "DJI_20260527144150_0001": pf.shot_record("DJI_20260527144150_0001", 0.0, {}),
    }
    record = pf.factor_record(_review(), photos, shots)
    assert record["photos"] == {
        "DJI_20260527135500_0100_MS_G.TIF": 0,
        "DJI_20260527145500_0100_MS_NIR.TIF": 1,
        "IMG_0001_1.tif": 2,
    }
    assert [f["method"] for f in record["flights"]] == ["panel", "day", "median"]
    assert record["counts"]["panel_shots"] == 1 and record["counts"]["flights"] == 3
    assert record["counts"]["day_flights"] == 1


def test_a_review_without_flight_ranges_is_refused() -> None:
    """A review of the home-shot step before flight ranges cannot assign photos."""
    with pytest.raises(ValueError, match="flight_ranges"):
        pf.factor_record({"home_shots": []}, [{"filename": "x"}], {})
    with pytest.raises(ValueError, match="flight_ranges"):
        pf.factor_record({"flight_ranges": [{"flight": 1, "first": "a", "last": "b"}]}, [], {})


def test_the_step_writes_the_factor_file_and_tags_the_panel_shots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The step measures the held home shots without our factors and tags the review."""
    monkeypatch.setenv(ihv_reflectance.FACTORS_ENV, str(tmp_path / "factors of a run before"))
    review = _review()
    held = tmp_path / pf.HELD_DIR
    held.mkdir(parents=True)
    frames = {}
    for shot, height in zip(review["home_shots"], (10.0, 0.0)):
        for name in shot["images"]:
            (held / name).write_bytes(
                f'<x:xmpmeta drone-dji:RelativeAltitude="{height:+.3f}"/>'.encode()
            )
            frames[name] = _frame(PANEL_VALUE[pf.band_of(name) or "G"])
    (tmp_path / pf.REVIEW_NAME).write_text(json.dumps(review))
    photos = [{"filename": n} for s in review["home_shots"] for n in s["images"]]
    (tmp_path / pf.SAVED_CACHE_NAME).write_text(json.dumps(photos))
    (tmp_path / "images.json").write_text("[]")
    later = {"stem": "DJI_20260527160000_0001", "height_m": 8.0, "bands": SURVEY_SPOTS}
    (tmp_path / pf.DAY_SHOTS_NAME).write_text(json.dumps([later]))
    record = pf.write_factors(tmp_path, read_band=lambda path: frames[path.name])
    written = json.loads((tmp_path / pf.FACTORS_NAME).read_text())
    assert written == json.loads(json.dumps(record))
    assert [f["method"] for f in written["flights"]] == ["panel", "day"]
    # Flight 1 lies from 14:41:50 to 15:00:00, between the panel shot of flight 0 at 13:40:50
    # and the survey shot at 16:00:00.
    own = written["flights"][0]["factors"]["G"]
    survey = pf.REFLECTANCE["G"] / SURVEY_SPOTS["G"]["value"]
    middle = (
        pf.stem_time("DJI_20260527144150_0001") + pf.stem_time("DJI_20260527150000_0200")
    ) // 2
    share = (middle - pf.stem_time("DJI_20260527134050_0001")) / (
        pf.stem_time(later["stem"]) - pf.stem_time("DJI_20260527134050_0001")
    )
    assert written["flights"][1]["factors"]["G"] == pytest.approx(
        own + (survey - own) * share, abs=1e-4
    )
    assert written["flights"][1]["day_shots"]["G"] == [
        "DJI_20260527134050_0001",
        later["stem"],
    ]
    assert len(written["photos"]) == 8
    tagged = json.loads((tmp_path / pf.REVIEW_NAME).read_text())
    assert [s["panel"] for s in tagged["home_shots"]] == [True, False]
    assert tagged["panel_shot_count"] == 1
    assert ihv_reflectance.FACTORS_ENV not in os.environ


# A survey record of a clean panel spot in each band, as the day-shot file holds it.
SURVEY_SPOTS = {
    band: {"k": 1.2, "n": 100, "value": 0.025, "cv": 0.01, "saturated": 0.0, "side": 40.0}
    for band in pf.BANDS
}


def _panel(stem: str, factors: dict[str, float | None]) -> dict:
    """Return a panel shot with these factors; None is a band that fails the rule."""
    return {
        "stem": stem,
        "panel": True,
        "reasons": [],
        "bands": {
            band: {"factor": value, "reasons": [] if value is not None else ["no_panel_spot"]}
            for band, value in factors.items()
        },
    }


def _same(value: float) -> dict[str, float | None]:
    return dict.fromkeys(pf.BANDS, value)


def test_a_time_between_two_hovers_takes_the_line_between_them() -> None:
    """Shots 2 minutes apart form one hover; other days and failed shots do not count."""
    shots = [
        _panel("DJI_20260527100000_0001", _same(5.0)),
        _panel("DJI_20260527100100_0002", _same(5.2)),
        {
            "stem": "DJI_20260527110000_0050",
            "panel": False,
            "reasons": ["height"],
            "bands": {},
        },
        _panel("DJI_20260527120000_0003", _same(6.1)),
        _panel("DJI_20260528110000_0001", _same(9.0)),
    ]
    day = pf.day_factors(pf.stem_time("DJI_20260527110030_0100"), shots)
    # The first hover has the median time 10:00:30 and the factor 5.1. The time 11:00:30 lies
    # 3600 of the 7170 seconds from it to the hover at 12:00:00.
    for band in pf.BANDS:
        assert day[band]["factor"] == pytest.approx(5.1 + 1.0 * 3600 / 7170, abs=1e-4)
        assert day[band]["shots"] == [
            "DJI_20260527100000_0001",
            "DJI_20260527100100_0002",
            "DJI_20260527120000_0003",
        ]


def test_a_time_on_one_side_takes_the_nearest_hover_that_gives_the_band() -> None:
    """Before each hover, a band takes the nearest hover where a shot passes that band."""
    shots = [
        _panel("DJI_20260527132846_0002", {"G": None, "R": 5.2, "RE": None, "NIR": None}),
        _panel("DJI_20260527134050_0001", _same(5.0)),
    ]
    day = pf.day_factors(pf.stem_time("DJI_20260527125400_0001"), shots)
    assert day["R"] == {"factor": 5.2, "shots": ["DJI_20260527132846_0002"]}
    assert day["G"] == {"factor": 5.0, "shots": ["DJI_20260527134050_0001"]}
    assert pf.day_factors(pf.stem_time("DJI_20260529120000_0001"), shots) == {}


def test_a_band_without_its_own_panel_takes_the_day_and_others_keep_the_panel() -> None:
    """A flight keeps each band of its own panel and fills a failed band from its day."""
    spots = _spots()
    spots["G"] = None
    own = pf.shot_record("DJI_20260527144150_0001", 8.0, spots)
    flight = pf.flight_record(
        {
            "flight": 0,
            "first": "DJI_20260527144150_0001",
            "last": "DJI_20260527150000_0200",
            "captures": 200,
        },
        [own],
    )
    filled = pf.fill_from_day(
        flight, pf.flight_time(flight), [own, _panel("DJI_20260527134050_0001", _same(5.0))]
    )
    assert filled["method"] == "panel"
    assert filled["band_methods"] == {"G": "day", "R": "panel", "RE": "panel", "NIR": "panel"}
    assert filled["factors"]["G"] == 5.0 and filled["factors"]["R"] == flight["factors"]["R"]
    assert filled["day_shots"] == {"G": ["DJI_20260527134050_0001"]}
    assert pf.fill_from_day(flight, None, [own]) == flight


def test_the_band_of_a_file_name() -> None:
    """Band files of the M3M name their band; the RGB frame names none."""
    assert pf.band_of("DJI_20251217115532_0001_MS_NIR_point1.TIF") == "NIR"
    assert pf.band_of("DJI_20251217115532_0001_MS_RE.TIF") == "RE"
    assert pf.band_of("DJI_20251217115532_0001_D_point1.JPG") is None
