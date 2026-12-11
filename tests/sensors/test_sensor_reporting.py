"""Check reporting contracts with small, independently specified observations."""

import pandas as pd
import pytest
from openpyxl import load_workbook
from pathlib import Path
import subprocess
import sys

from sensors.reporting.data import (
    analyze_snapshot,
    interval_windows,
    prepare_observations,
    rain_events,
)
from common.io.file_hashes import sha256_file
from sensors.reporting.prepare_sheets import comparison_dates, prepare
from sensors.reporting.assemble import document_requests, utf16_length
from sensors.reporting.tables import build_tables
import json


def test_windows_cover_selection_once_with_exclusive_stop():
    """Split a selection into contiguous windows up to 31 days and require a timezone."""
    windows = list(interval_windows("2026-10-01T07:00:00Z", "2026-11-12T05:00:00Z"))
    assert len(windows) == 2
    assert windows[0][0] == pd.Timestamp("2026-10-01T07:00:00Z")
    assert windows[0][1] == windows[1][0]
    assert windows[-1][1] == pd.Timestamp("2026-11-12T05:00:00Z")
    assert all(b - a <= pd.Timedelta(days=31) for a, b in windows)
    with pytest.raises(ValueError, match="timezone"):
        list(interval_windows("2026-10-01", "2026-11-01"))


def test_unknown_matric_units_are_not_accepted_and_source_stays_intact():
    """Exclude matric values with unknown units and leave the source frame unchanged."""
    source = pd.DataFrame(
        {
            "time": ["2026-11-03T08:00:00Z"] * 2,
            "sensor": ["one", "two"],
            "measurement": ["matric_potential_kpa"] * 2,
            "value": [-10.0, -0.1234],
            "potential_quality": [
                "reported_kpa_calibration_not_validated",
                "unknown_first_field_units",
            ],
        }
    )
    before = source.copy(deep=True)
    observations, audit = prepare_observations(source)
    pd.testing.assert_frame_equal(source, before)
    assert observations.accepted_value.tolist()[0] == -10.0
    assert pd.isna(observations.accepted_value.tolist()[1])
    assert audit["excluded"] == 1


@pytest.mark.parametrize("missing_device", [False, True])
def test_empty_csv_metadata_keeps_fallbacks_and_values(missing_device):
    """Accept CSV-inferred empty metadata without warnings or source mutation."""
    source = pd.DataFrame(
        {
            "time": ["2026-11-03T08:00:00Z"],
            "sensor": ["weather-alias"],
            "device_name": [float("nan") if missing_device else "weather-station"],
            "measurement": ["atmos_precipitation_mm"],
            "value": [0.017],
            "block": [float("nan")],
            "slope": [float("nan")],
        }
    )
    before = source.copy(deep=True)
    observations, audit = prepare_observations(source)
    pd.testing.assert_frame_equal(source, before)
    assert observations.device_name.tolist() == [
        "weather-alias" if missing_device else "weather-station"
    ]
    assert observations.block.tolist() == ["unassigned"]
    assert observations.slope.tolist() == ["unassigned"]
    assert observations.accepted_value.tolist() == [0.017]
    assert audit == {"rows": 1, "excluded": 0}


def test_rain_clusters_are_sensor_specific_and_threshold_is_explicit():
    """Cluster rain per sensor by dry gap and mark substantial events by the given minimum."""
    rain = pd.DataFrame(
        {
            "time": pd.to_datetime(
                [
                    "2026-11-03T08:00Z",
                    "2026-11-03T09:00Z",
                    "2026-11-04T10:00Z",
                    "2026-11-03T08:00Z",
                ],
                utc=True,
            ),
            "series": ["a", "a", "a", "b"],
            "accepted_value": [0.2, 0.3, 0.017, 1.0],
        }
    )
    events = rain_events(rain, dry_gap_hours=6, minimum_mm=0.1)
    assert events.recorded_mm.tolist() == [0.5, 1.0, 0.017]
    assert events.substantial.tolist() == [True, True, False]


def test_pressure_units_follow_sensor_model_instead_of_shared_field_name():
    """Choose the pressure unit from the sensor model, not the shared field name."""
    source = pd.DataFrame(
        dict(
            time=["2026-11-03T08:00Z"] * 2,
            sensor=["a", "b"],
            device_name=["EM500-CO2-915M-1", "EM500-PP-4842"],
            measurement=["pressure"] * 2,
            value=[1010.5, 245],
        )
    )
    observations, _ = prepare_observations(source)
    assert observations.unit.tolist() == ["hPa", "kPa"]


def test_humidity_sensor_temperature_is_temperature_and_can_be_below_zero():
    """Report humidity sensor temperature in degrees C and accept values below zero."""
    source = pd.DataFrame(
        dict(
            time=["2026-11-03T08:00Z"],
            sensor=["a"],
            measurement=["atmos_humidity_sensor_temperature_c"],
            value=[-2.0],
        )
    )
    observations, audit = prepare_observations(source)
    assert observations.unit.tolist() == ["°C"]
    assert observations.accepted_value.tolist() == [-2.0]
    assert audit["excluded"] == 0


def test_docs_requests_use_utf16_indexes_for_non_bmp_text():
    """Count Google Docs indexes in UTF-16 units so emoji text keeps styles aligned."""
    plan = document_requests(
        dict(title="Tree 🌳", blocks=[dict(kind="paragraph", text="Rain")]), "t.0"
    )
    assert utf16_length("Tree 🌳") == 7
    styles = [
        r["updateParagraphStyle"] for r in plan["requests"] if "updateParagraphStyle" in r
    ]
    assert styles[-1]["range"]["startIndex"] == 9


def test_temperature_only_export_can_create_figures_without_rain(tmp_path):
    """Create every figure from a temperature-only snapshot that has no rain data."""
    from sensors.reporting.plot import create_figures

    source, output, figures = (
        tmp_path / "snapshot",
        tmp_path / "analysis",
        tmp_path / "figures",
    )
    source.mkdir()
    path = source / "temperature.csv.gz"
    pd.DataFrame(
        dict(
            time=pd.date_range("2026-10-01T07:00Z", periods=48, freq="h"),
            sensor="a",
            device_name="a",
            measurement="temperature",
            value=15.0,
            block="F",
            slope="upslope",
        )
    ).to_csv(path, index=False)
    (source / "manifest.json").write_text(
        json.dumps(
            dict(
                complete=True,
                config=dict(
                    start="2026-10-01T00:00:00-07:00",
                    stop="2026-10-03T00:00:00-07:00",
                    measurements=["temperature"],
                ),
                files=dict(
                    temperature=dict(path=path.name, rows=48, sha256=sha256_file(path))
                ),
            )
        )
    )
    analyze_snapshot(source, output)
    create_figures(output, figures)
    assert len(list(figures.glob("*.png"))) == 4
    assert all(p.stat().st_size > 5000 for p in figures.glob("*.png"))


def test_fallback_day_keeps_25_hours_and_missing_rain_is_not_zero(tmp_path):
    """Keep 25 hours on the fall-back day and report missing rain as blank, not zero."""
    source, output = tmp_path / "snapshot", tmp_path / "analysis"
    source.mkdir()
    times = pd.date_range("2026-11-01T07:00Z", periods=25, freq="h")
    files = {}
    for measurement, values in [
        ("soil_water", list(range(1, 26))),
        ("atmos_precipitation_mm", [0.0] * 25),
    ]:
        path = source / f"{measurement}.csv.gz"
        pd.DataFrame(
            dict(
                time=times,
                sensor="a",
                device_name="a",
                measurement=measurement,
                value=values,
                block="F",
                slope="upslope",
            )
        ).to_csv(path, index=False)
        files[measurement] = dict(path=path.name, rows=25, sha256=sha256_file(path))
    (source / "manifest.json").write_text(
        json.dumps(
            dict(
                complete=True,
                files=files,
                config=dict(
                    start="2026-11-01T00:00:00-07:00",
                    stop="2026-11-03T00:00:00-08:00",
                    measurements=list(files),
                    base_url="https://example.invalid/anonymous/v1",
                ),
            )
        )
    )
    result = analyze_snapshot(source, output)
    assert result["rows"] == 50
    daily = pd.read_csv(output / "daily.csv")
    assert daily["a::soil_water"].iloc[0] == 13
    assert pd.isna(daily["a::soil_water"].iloc[1])
    rain = pd.read_csv(output / "rain_daily.csv")
    assert rain["sum"].iloc[0] == 0
    assert pd.isna(rain["sum"].iloc[1])
    assert rain.selected_seconds.tolist() == [25 * 3600, 24 * 3600]
    workbook = prepare(output, pre_date="2026-11-01", post_date="2026-11-02")
    assert len(workbook["sheets"]["Hourly_source"]["values"]) == 50
    assert "C2:C26" in workbook["sheets"]["Daily"]["formulas"]["B2"]
    assert "C27:C50" in workbook["sheets"]["Daily"]["formulas"]["B3"]
    hourly_spec = workbook["sheets"]["Hourly_source"]
    hourly_spec["headerRow"] = None
    hourly_spec["numberFormats"]["D2"] = "0.000"
    (output / "workbook-input.json").write_text(json.dumps(workbook))
    xlsx = tmp_path / "report" / "sensors.xlsx"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "sensors.reporting.workbook",
            "--analysis",
            str(output),
            "--output",
            str(xlsx),
        ],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
        capture_output=True,
        text=True,
    )
    saved = load_workbook(xlsx)
    try:
        assert saved.sheetnames == workbook["sheetOrder"]
        hourly = saved["Hourly_source"]
        assert hourly.freeze_panes == "C1"
        assert hourly["D1"].value == "a::precipitation_mm"
        assert hourly["D2"].value == 0
        assert hourly["D2"].number_format == "0.000"
        assert hourly["D27"].value is None
        assert hourly["B2"].number_format == "mmm d, yyyy"
        assert saved["Daily"]["C2"].value == (
            "=IF(COUNT('Hourly_source'!D2:D26)>=1,SUM('Hourly_source'!D2:D26),\"\")"
        )
        assert saved["Overview"]["A6"].font.bold
    finally:
        saved.close()
    tables = build_tables(output, "2026-11-01", "2026-11-02")
    assert tables["soil_single"]["rows"][1] == ["F upslope\na", "13.00", "n.a.", "n.a."]
    with (source / "soil_water.csv.gz").open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        analyze_snapshot(source, output)


def test_observation_counts_expose_sparse_hours_without_changing_values(tmp_path):
    """Count accepted zeroes, exclusions, partial hours and both fallback hours."""
    source, output = tmp_path / "snapshot", tmp_path / "analysis"
    source.mkdir()
    files = {}
    for measurement, times, values in [
        (
            "soil_water",
            [
                "2026-11-01T07:35Z",
                "2026-11-01T07:40Z",
                "2026-11-01T08:05Z",
                "2026-11-01T08:30Z",
                "2026-11-01T09:29Z",
            ],
            [10.0, 101.0, 0.0, 12.0, 11.0],
        ),
        ("atmos_precipitation_mm", ["2026-11-01T07:35Z"], [0.0]),
    ]:
        path = source / f"{measurement}.csv.gz"
        pd.DataFrame(
            dict(
                time=times,
                sensor="one",
                device_name="SE01-LS-1",
                measurement=measurement,
                value=values,
                block="Cc",
                slope="downslope",
            )
        ).to_csv(path, index=False)
        files[measurement] = dict(path=path.name, rows=len(values), sha256=sha256_file(path))
    manifest = dict(
        complete=True,
        config=dict(
            start="2026-11-01T07:30Z",
            stop="2026-11-03T07:30Z",
            measurements=list(files),
            base_url="https://example.invalid/anonymous/v1",
        ),
        files=files,
    )
    (source / "manifest.json").write_text(json.dumps(manifest))
    analyze_snapshot(source, output, minimum_daily_hours=1)
    counts = pd.read_csv(output / "hourly_observation_counts.csv.gz", index_col=0)
    series = "SE01-LS-1::soil_water"
    assert counts[series].tolist() == [1, 2, 1] + [0] * 46
    assert pd.to_datetime(counts.index, utc=True).is_unique
    inventory = pd.read_csv(output / "inventory.csv", index_col=0)
    row = inventory.loc[series]
    assert (row.n_source, row.n_accepted, row.observed_hours, row.selected_hours) == (
        5,
        4,
        3,
        49,
    )
    assert row.accepted_per_elapsed_hour == pytest.approx(4 / 48)
    assert row.median_accepted_per_clock_hour == 0
    hourly = pd.read_csv(output / "hourly.csv.gz", index_col=0)
    assert hourly[series].iloc[:3].tolist() == [10, 6, 11]
    assert hourly[series].iloc[3:].isna().all()
    tables = build_tables(output, "2026-11-01", "2026-11-02")
    table = tables["completeness"]["rows"]
    soil_row = next(r for r in table[1:] if "::soil_water" in r[0])
    assert soil_row[1:] == ["5", "4", "1", "3 / 49", "0.08", "0.00"]
    workbook = prepare(output, pre_date="2026-11-01", post_date="2026-11-02")
    assert workbook["sheets"]["Completeness"]["values"] == table


def _rain_events() -> pd.DataFrame:
    """Return two substantial events and one larger event that is not substantial."""
    return pd.DataFrame(
        dict(
            substantial=[True, True, False],
            recorded_mm=[5.0, 12.0, 30.0],
            # 05:00 UTC on November 5 is 21:00 Pacific time on November 4.
            start=["2026-11-02T18:00:00Z", "2026-11-05T05:00:00Z", "2026-11-08T00:00:00Z"],
        )
    )


def test_comparison_days_bracket_the_largest_substantial_rain_in_local_time():
    """Start the day before the event's local day and end seven days after it."""
    stop = "2026-11-20T00:00:00-08:00"
    dates = [f"2026-11-{day:02d}" for day in range(1, 20)]
    assert comparison_dates(stop, _rain_events(), dates, None, None) == (
        "2026-11-03",
        "2026-11-11",
    )
    assert comparison_dates(stop, _rain_events(), dates, "2026-11-01", None) == (
        "2026-11-01",
        "2026-11-11",
    )


def test_comparison_end_stops_at_the_last_full_day():
    """Use the last full day when the period ends within seven days of the rain."""
    stop = "2026-11-08T00:00:00-08:00"
    dates = [f"2026-11-{day:02d}" for day in range(1, 8)]
    assert comparison_dates(stop, _rain_events(), dates, None, None) == (
        "2026-11-03",
        "2026-11-07",
    )


def test_comparison_days_need_rain_or_ordered_selected_days():
    """Refuse to guess without substantial rain, and refuse reversed or outside days."""
    stop = "2026-11-08T00:00:00-08:00"
    dates = [f"2026-11-{day:02d}" for day in range(1, 8)]
    no_rain = _rain_events().assign(substantial=False)
    with pytest.raises(ValueError, match="no substantial rain"):
        comparison_dates(stop, no_rain, dates, "2026-11-02", None)
    for pre_date, post_date in [("2026-11-05", "2026-11-02"), ("2026-11-02", "2026-11-09")]:
        with pytest.raises(ValueError, match="ordered days inside the selected period"):
            comparison_dates(stop, no_rain, dates, pre_date, post_date)
