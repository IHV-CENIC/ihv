"""Falsify CSV decoding, temporal aggregation, fault handling, and notebook execution."""

from pathlib import Path
import csv
import json
import os
import subprocess
import sys

import matplotlib
import numpy as np
import pandas as pd
import polars as pl
import pytest

from sensors.influxdb import sensor_csv_analysis as analysis
from sensors.influxdb import sensor_notebook_documents as documents
from sensors.influxdb.matric_response import decode_response


@pytest.fixture
def sensor_csv(tmp_path):
    """Include aliases, native-tag copies, conflicts, status faults, and partial fields."""
    rows = []

    def add(device, measurement, value, hour=0, block="P", slope="upslope", minute=0):
        rows.append(
            {
                "timestamp": f"2026-03-21T{hour + 8:02d}:{minute:02d}:00Z",
                "device_name": device,
                "measurement": measurement,
                "value": value,
                "block": block,
                "slope": slope,
                "source_tags_json": "{}",
                "value_type": "string",
            }
        )

    water = "device_frmpayload_data_water_SOIL1"
    for hour in range(6):
        add("SE0X-LS-1", water, str(20 + hour), hour)
        add("SE0X-LS-1", "device_frmpayload_data_water_SOIL2", str(30 + hour), hour)
        add("SE0X-LS-1", "device_frmpayload_data_temp_SOIL1", "18", hour)
        add("SDI-12-LS-US915-1", analysis.RAW, f"{-400 - 10 * hour}.0 18.5v", hour)
    add("SE0X-LS-1", water, "20")  # Native tag duplicate cannot weight a median.
    add("SE0X-LS-1", water, "100", minute=30)
    add("SDI-12-LS-US915-1", analysis.DIRECT, "-400.0 18.5v")
    add("SE0X-LS-1", water, "28", hour=1)  # Conflicting exact key.
    add("SE0X-LS-1", analysis.FLAG, "0", hour=2)
    add("SE0X-LS-1", water, "101", hour=6)
    add("SDI-12-LS-US915-4", analysis.RAW, "0.0 16.2v", block="B North")
    add("SDI-12-LS-US915-2", analysis.RAW, "0.0462 81", block="Cc")
    add("SDI-12-LS-US915-2", analysis.RAW, "-1917.2 1", block="Cc", hour=7)
    atmos = "0+1004.1+0.125+0+0+2.31+95.5+3.65+26.2+1.89+100.79+0.55+28.9+0.0-1.5+0-0.22+2."
    add(analysis.ATMOS41_DEVICE, analysis.RAW, atmos, block="I")
    add(analysis.ATMOS41_DEVICE, analysis.RAW, atmos, block="I")
    add(analysis.ATMOS41_DEVICE, analysis.RAW, atmos, block="I", minute=30)
    add("unknown", "counter", "1", block="X")
    path = tmp_path / "sensors.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def load(path, tmp_path):
    selection = analysis.CsvSelection(
        start="2026-03-21T00:00:00-07:00", stop="2026-03-22T00:00:00-07:00"
    )
    data = analysis.read_sensor_csv(
        path, selection, working_path=tmp_path / "selected.parquet"
    )
    observations = analysis.decode_observations(data.raw)
    return data, observations, selection


def test_source_preservation_inventory_and_filters(sensor_csv, tmp_path):
    before = sensor_csv.read_bytes()
    dataset, observations, selection = load(sensor_csv, tmp_path)
    assert sensor_csv.read_bytes() == before
    assert dataset.receipt["rows_scanned"] == int(dataset.inventory.rows.sum())
    assert dataset.receipt["rows_selected"] < dataset.receipt["rows_scanned"]
    assert "counter" in set(dataset.inventory.measurement)
    assert analysis.to_pandas(observations).shape[0] > 0
    with pytest.raises(FileExistsError):
        analysis.read_sensor_csv(
            sensor_csv, selection, working_path=tmp_path / "selected.parquet"
        )
    narrowed = analysis.read_sensor_csv(
        sensor_csv,
        analysis.CsvSelection(
            start=selection.start,
            stop=selection.stop,
            blocks=("B North",),
            devices=("SDI-12-LS-US915-4",),
        ),
        working_path=tmp_path / "narrow.parquet",
    )
    assert narrowed.receipt["rows_selected"] == 1


def test_alias_dedup_conflict_fault_zero_and_rain(sensor_csv, tmp_path):
    _, observations, selection = load(sensor_csv, tmp_path)
    hourly, daily, coverage, _ = analysis.aggregate_channels(
        observations, selection, minimum_daily_hours=4
    )
    water = hourly["SE0X-LS-1::soil_water_probe1"].dropna()
    assert water.iloc[0] == 60  # Median(20,100), not duplicate-weighted median(20,20,100).
    assert len(water) == 4  # Conflict, flag=0, and VWC>100 are missing.
    assert hourly["SDI-12-LS-US915-4::matric_potential_kpa"].dropna().tolist() == [0]
    rain = hourly[f"{analysis.ATMOS41_DEVICE}::precipitation_mm"].dropna()
    assert rain.tolist() == [0.25]  # Two distinct times, not three native copies.
    assert len(hourly) == 24
    assert daily["SE0X-LS-1::soil_water_probe1"].notna().sum() == 1
    assert coverage["SE0X-LS-1::soil_water_probe1"].sum() == 4
    quality = analysis.to_pandas(
        observations.filter(pl.col("quality") == "conflicting_exact_key"), limit=None
    )
    assert quality.accepted_value.isna().all()


@pytest.mark.parametrize(
    "raw,potential,temp,checksum",
    [
        ("0.0 16.2v", 0, 16.2, "unavailable"),
        ("0-11.1 13.4v@N ", -11.1, 13.4, "verified"),
        ("0.0 9.5v6", 0, 9.5, "legacy_verified_crc_unavailable"),
        ("\t-34.8 22.3\rk@l", -34.8, 22.3, "verified"),
        ("0-40.5+20.2", -40.5, 20.2, "not_present"),
    ],
)
def test_matric_framing(raw, potential, temp, checksum):
    result = decode_response(raw)
    assert result is not None
    assert (result.potential_kpa, result.temperature_raw, result.checksum_status) == (
        potential,
        temp,
        checksum,
    )
    fields = analysis._matric_fields(raw, "SDI-12-LS-US915-1", analysis.CC_SCALE_CHANGE)
    assert fields["matric_temperature_c"] == temp


@pytest.mark.parametrize(
    "raw", ["0-11.1 13.4v@O", "0.0 16.2garbage", "0.0 -9992v", "0-40+20+99"]
)
def test_matric_bad_frames_rejected(raw):
    assert decode_response(raw) is None


def test_temperature_estimates_preserve_raw_and_potential():
    t = analysis.CC_SCALE_CHANGE - pd.Timedelta(days=1)
    early = analysis._matric_fields("0.0462 81", "SDI-12-LS-US915-2", t)
    assert early["matric_potential_kpa"] == 0.0462
    assert np.isnan(early["matric_temperature_c"])
    assert early["matric_temperature_estimate_c"] == pytest.approx(27.2222222222)
    later = analysis._matric_fields("-577.4 20.", "SDI-12-LS-US915-2", t)
    assert np.isnan(later["matric_temperature_c"])
    assert later["matric_temperature_estimate_c"] == 20
    digit = analysis._matric_fields("-1917.2 1", "SDI-12-LS-US915-2", t)
    assert np.isnan(digit["matric_temperature_estimate_c"])


def test_elapsed_slopes_paired_support_thresholds_and_edge_gaps():
    index = pd.date_range("2026-03-08T08:00Z", periods=12, freq="h").tz_convert(analysis.TZ)
    series = pd.Series(-400 - np.arange(12) * 10.0, index=index)
    series.iloc[2] = np.nan
    frame = pd.DataFrame({"a": series, "b": series + 5, "d::matric_potential_kpa": series})
    assert analysis.drying_slopes(series).iloc[5] == pytest.approx(-10)
    paired = analysis.paired_differences(frame, ["a", "b"])
    assert paired.iloc[0].paired_hours == 11
    assert paired.iloc[0].median_A_minus_B == -5
    thresholds = analysis.threshold_summary(frame, (-500,))
    assert thresholds.iloc[0].hours_at_or_below == 2
    assert thresholds.iloc[0].observed_hours == 11
    gaps = analysis.gap_table(frame, minimum_hours=1)
    assert set(gaps.missing_hours) == {1}
    assert len(index) == 12  # Elapsed hours remain regular across the local DST jump.


@pytest.mark.parametrize("hub_mode", [False, True])
def test_notebook_runs_all_cells_and_writes_charts(sensor_csv, tmp_path, hub_mode):
    """Use a fresh process with a real fixture and the exact generated cell order."""
    script = tmp_path / "execute.py"
    script.write_text(
        "\n".join(
            "# cell\n" + "".join(cell["source"])
            for cell in documents.render_analysis_notebook()["cells"]
            if cell["cell_type"] == "code"
        )
    )
    env = {
        **os.environ,
        "IHV_SENSOR_CSV": str(sensor_csv),
        "IHV_SENSOR_ANALYSIS_OUTPUT": str(tmp_path / "out"),
        "MPLBACKEND": "Agg",
        "PYTHONWARNINGS": "error",
    }
    if hub_mode:
        env["JUPYTERHUB_SERVICE_PREFIX"] = "/user/test/"
        env["NOTEBOOK_REPO_ROOT"] = str(Path.cwd())
    result = subprocess.run(
        [sys.executable, str(script)],
        env=env,
        cwd=tmp_path if hub_mode else None,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    manifests = list((tmp_path / "out").glob("sensor-data-analysis/*/manifest.json"))
    assert len(manifests) == 1
    receipt = json.loads(manifests[0].read_text())
    assert receipt["source_sha256"] == analysis.sha256_file(sensor_csv)
    assert receipt["source_stat_unchanged_after_analysis"]
    assert "cc_march_raw_excursion" in receipt["charts"]
    assert all(
        Path(paths["png"]).stat().st_size > 1000 for paths in receipt["charts"].values()
    )


def test_notebook_read_reruns_reuse_only_completed_unchanged_data(
    sensor_csv, tmp_path, monkeypatch
):
    monkeypatch.setenv("IHV_SENSOR_CSV", str(sensor_csv))
    monkeypatch.setenv("IHV_SENSOR_ANALYSIS_OUTPUT", str(tmp_path / "out"))
    codes = [
        "".join(c["source"])
        for c in documents.render_analysis_notebook()["cells"]
        if c["cell_type"] == "code"
    ]
    scope = {}
    for code in codes[:3]:
        exec(code, scope)
    scope["display"] = lambda *_: None
    partial = scope["run_dir"] / "selected-native.parquet"
    partial.write_bytes(b"unfinished prior attempt")
    source_bytes = sensor_csv.read_bytes()
    read = analysis.read_sensor_csv
    calls = []

    def counted_read(*args, **kwargs):
        calls.append(kwargs["working_path"])
        return read(*args, **kwargs)

    monkeypatch.setattr(analysis, "read_sensor_csv", counted_read)
    exec(codes[3], scope)
    first = scope["dataset"]
    assert calls[0] != partial
    exec(codes[3], scope)
    assert scope["dataset"] is first and len(calls) == 1
    scope["selection"] = analysis.CsvSelection(blocks=("B North",))
    exec(codes[3], scope)
    assert len(calls) == 2 and calls[1] != calls[0]
    assert scope["dataset"].receipt["rows_selected"] == 1
    # A missing working copy invalidates an otherwise matching completed read.
    calls[1].unlink()
    exec(codes[3], scope)
    assert len(calls) == 3 and calls[2] not in calls[:2]
    # A changed source identity also requires a fresh read.
    stat = sensor_csv.stat()
    os.utime(sensor_csv, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    exec(codes[3], scope)
    assert len(calls) == 4 and calls[3] not in calls[:3]
    assert partial.read_bytes() == b"unfinished prior attempt"
    assert sensor_csv.read_bytes() == source_bytes


def test_figures_preserve_missing_values(sensor_csv, tmp_path):
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _, observations, selection = load(sensor_csv, tmp_path)
    hourly, daily, _, metadata = analysis.aggregate_channels(
        observations, selection, minimum_daily_hours=1
    )
    fig = analysis.plot_block(daily, metadata, "P")
    assert len(fig.axes) == 3
    assert len(fig.axes[0].lines) == 2
    fig.savefig(tmp_path / "chart.png")
    plt.close(fig)
    column = "SE0X-LS-1::soil_water_probe1"
    fig = analysis.plot_channels(hourly, metadata, [column], title="Probe", ylabel="% VWC")
    assert np.isnan(fig.axes[0].lines[0].get_ydata()).sum() == 20
    plt.close(fig)


def test_rejected_matric_response_cannot_poison_hourly_median(sensor_csv, tmp_path):
    """A rejected response beside valid readings must be null in aggregate input."""
    frame = pd.read_csv(sensor_csv, dtype=str, keep_default_na=False)
    bad = frame.loc[frame.device_name.eq("SDI-12-LS-US915-1")].iloc[0].copy()
    bad["timestamp"] = "2026-03-21T08:15:00Z"
    bad["value"] = ">-597.1 30."
    pd.concat([frame, bad.to_frame().T], ignore_index=True).to_csv(sensor_csv, index=False)
    _, observations, selection = load(sensor_csv, tmp_path)
    hourly, _, _, _ = analysis.aggregate_channels(observations, selection)
    assert hourly["SDI-12-LS-US915-1::matric_potential_kpa"].iloc[1] == -400
    rejected = observations.filter(
        (pl.col("value") == ">-597.1 30.") & (pl.col("channel") == "matric_potential_kpa")
    ).collect()
    assert rejected["accepted_value"].null_count() == 1


def test_hub_lists_exports_and_requires_selection_before_writing(
    tmp_path, monkeypatch, capsys
):
    export_dir = tmp_path / "sensor-exports"
    for name in ("old", "new"):
        path = export_dir / name / "sensor-data.csv"
        path.parent.mkdir(parents=True)
        path.write_text("timestamp,device_name,measurement,value\n")
    (export_dir / "renamed.csv").write_text("timestamp,device_name,measurement,value\n")
    checkpoint = export_dir / "old/.ipynb_checkpoints/sensor-data-checkpoint.csv"
    checkpoint.parent.mkdir()
    checkpoint.write_text("timestamp,device_name,measurement,value\n")
    monkeypatch.setenv("JUPYTERHUB_SERVICE_PREFIX", "/user/test/")
    monkeypatch.setenv("IHV_SENSOR_EXPORT_DIR", str(export_dir))
    monkeypatch.delenv("IHV_SENSOR_CSV", raising=False)
    cells = [
        c for c in documents.render_analysis_notebook()["cells"] if c["cell_type"] == "code"
    ]
    scope = {}
    exec("".join(cells[0]["source"]), scope)
    exec("".join(cells[1]["source"]), scope)
    assert "CSV_PATH" not in scope
    with pytest.raises(ValueError, match="Set CSV_FILE"):
        exec("".join(cells[2]["source"]), scope)
    output = capsys.readouterr().out
    assert f"CSV folder: {export_dir}" in output
    assert "old/sensor-data.csv" in output
    assert "new/sensor-data.csv" in output
    assert "renamed.csv" in output
    assert "checkpoint.csv" not in output
    assert "run_dir" not in scope


@pytest.mark.parametrize("absolute", [False, True])
def test_hub_csv_choice_resolves_from_export_folder_and_beats_environment(
    sensor_csv, tmp_path, monkeypatch, absolute
):
    export_dir = tmp_path / "sensor-exports"
    selected = export_dir / "chosen/sensor-data.csv"
    selected.parent.mkdir(parents=True)
    selected.write_bytes(sensor_csv.read_bytes())
    original = selected.read_bytes()
    monkeypatch.setenv("JUPYTERHUB_SERVICE_PREFIX", "/user/test/")
    monkeypatch.setenv("IHV_SENSOR_EXPORT_DIR", str(export_dir))
    monkeypatch.setenv("IHV_SENSOR_CSV", str(tmp_path / "wrong.csv"))
    monkeypatch.setenv("IHV_SENSOR_ANALYSIS_OUTPUT", str(tmp_path / "out"))
    cells = [
        c for c in documents.render_analysis_notebook()["cells"] if c["cell_type"] == "code"
    ]
    scope = {}
    exec("".join(cells[0]["source"]), scope)
    # The notebook may be opened in a folder unrelated to the export directory.
    monkeypatch.chdir(tmp_path)
    exec("".join(cells[1]["source"]), scope)
    choice = str(selected) if absolute else "chosen/sensor-data.csv"
    config = "".join(cells[2]["source"]).replace('CSV_FILE = ""', f"CSV_FILE = {choice!r}")
    exec(config, scope)
    assert scope["CSV_PATH"] == selected
    assert scope["source_hash"] == analysis.sha256_file(selected)
    assert selected.read_bytes() == original
