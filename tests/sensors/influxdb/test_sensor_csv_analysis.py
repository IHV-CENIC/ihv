"""Falsify CSV decoding, temporal aggregation, fault handling, and notebook execution."""

from pathlib import Path
import hashlib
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
from sensors.influxdb import sensor_csv_decoding as decoding
from sensors.influxdb.notebook_generation import sensor_csv_analysis_notebook as documents
from sensors.influxdb.matric_response import decode_response
from tests.support.sensor_csv_analysis_test_support import load
from tests.support.sensor_csv_analysis_test_support import sensor_csv as sensor_csv


def test_source_preservation_inventory_and_filters(sensor_csv, tmp_path):
    """Preserve CSV bytes, inventory all channels, and apply combined selection filters."""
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
    """Keep alias deduplication, rejected conflicts, zero potential, and interval rain sums."""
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
        ("0.0 14.7\rv", 0.0, 14.7, "unavailable"),
        (r"0.0 14.7\rv", 0.0, 14.7, "unavailable"),
        (r"-1.1 14.5\r", -1.1, 14.5, "not_present"),
        (r"0-1.1+14.5\r\n", -1.1, 14.5, "not_present"),
    ],
)
def test_matric_framing(raw, potential, temp, checksum):
    """Decode supported response frames without losing complete temperatures or checksums."""
    result = decode_response(raw)
    assert result is not None
    assert (result.potential_kpa, result.temperature_raw, result.checksum_status) == (
        potential,
        temp,
        checksum,
    )
    fields = decoding._matric_fields(raw, "SDI-12-LS-US915-1", decoding.CC_SCALE_CHANGE)
    assert fields["matric_temperature_c"] == temp


@pytest.mark.parametrize(
    "raw",
    [
        "0-11.1 13.4v@O",
        "0.0 16.2garbage",
        "0.0 -9992v",
        "0-40+20+99",
        r"0.0 9.5v\n",
        r"0.0 14.7\rv7",
        r"0.0 14.7\rjunkv",
        r"0.0 14.7\t",
        r"0.0 14.7\r+1",
    ],
)
def test_matric_bad_frames_rejected(raw):
    """Reject invalid checksums, malformed responses, and device error values."""
    assert decode_response(raw) is None


@pytest.mark.parametrize("ending", ["", r"\r", r"\r\n"])
def test_temperature_estimates_preserve_raw_and_potential(ending):
    """Keep early temperature assumptions separate from complete reported temperatures."""
    t = decoding.CC_SCALE_CHANGE - pd.Timedelta(days=1)
    early = decoding._matric_fields("0.0462 81" + ending, "SDI-12-LS-US915-2", t)
    assert early["matric_potential_kpa"] == 0.0462
    assert np.isnan(early["matric_temperature_c"])
    assert early["matric_temperature_estimate_c"] == pytest.approx(27.2222222222)
    later = decoding._matric_fields("-577.4 20.", "SDI-12-LS-US915-2", t)
    assert np.isnan(later["matric_temperature_c"])
    assert later["matric_temperature_estimate_c"] == 20
    digit = decoding._matric_fields("-1917.2 1", "SDI-12-LS-US915-2", t)
    assert np.isnan(digit["matric_temperature_estimate_c"])


@pytest.mark.parametrize("ending", ["", r"\r", r"\r\n"])
def test_cc_single_digit_temperature_stays_unrecoverable_with_framing(ending):
    """Framing characters cannot make a truncated temperature look complete."""
    fields = decoding._matric_fields(
        "0.0462 8" + ending,
        "SDI-12-LS-US915-2",
        decoding.CC_SCALE_CHANGE - pd.Timedelta(days=1),
    )
    assert fields["potential_quality"] == "early_first_field_assumed_kpa"
    assert np.isnan(fields["matric_temperature_c"])
    assert np.isnan(fields["matric_temperature_estimate_c"])
    assert fields["temperature_second_field_raw"] == 8.0


def test_elapsed_slopes_paired_support_thresholds_and_edge_gaps():
    """Use elapsed-hour windows, shared observations, and explicit missing bins across DST."""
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
    assert receipt["source_sha256"] is None
    assert receipt["source_stat_unchanged_after_analysis"]
    helper = Path("sensors/influxdb/sensor_csv_analysis.py")
    assert receipt["helper_sha256"][helper.name] == analysis.sha256_file(helper)
    assert "cc_march_raw_excursion" in receipt["charts"]
    assert all(
        Path(paths["png"]).stat().st_size > 1000 for paths in receipt["charts"].values()
    )


@pytest.mark.parametrize("code_index", [3, 4])
def test_notebook_missing_kernel_state_reports_recovery_before_work(code_index):
    """Reject missing kernel variables before starting another preparation stage."""
    codes = [
        "".join(c["source"])
        for c in documents.render_analysis_notebook()["cells"]
        if c["cell_type"] == "code"
    ]
    with pytest.raises(RuntimeError, match="Saved notebook outputs do not restore variables"):
        exec(codes[code_index], {})


def test_figures_preserve_missing_values(sensor_csv, tmp_path):
    """Keep missing bins visible in both block and selected-series figures."""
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
    """List visible export files and reject a missing selection before creating output."""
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
    """Resolve explicit CSV choices from the export folder without changing source bytes."""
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
    assert scope["source_hash"] is None
    assert selected.read_bytes() == original


@pytest.mark.parametrize("size", [0, 8 * 1024 * 1024 + 31])
def test_saved_notebook_hash_api_matches_standard_digest(tmp_path, size):
    """Saved notebooks retain exact SHA256 results for empty and multiblock files."""
    from common.io.file_hashes import sha256_file

    content = (bytes(range(256)) * ((size + 255) // 256))[:size]
    path = tmp_path / "source.csv"
    path.write_bytes(content)
    expected = hashlib.sha256(content).hexdigest()
    assert analysis.sha256_file(path) == expected
    assert sha256_file(path) == expected
    assert path.read_bytes() == content


def test_saved_notebook_hash_api_keeps_file_errors(tmp_path):
    """A missing source remains a file error through the existing notebook interface."""
    with pytest.raises(FileNotFoundError):
        analysis.sha256_file(tmp_path / "missing.csv")
