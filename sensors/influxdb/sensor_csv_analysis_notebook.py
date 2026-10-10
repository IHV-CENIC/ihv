"""Render the CSV analysis notebook with editable controls and clean outputs."""

from __future__ import annotations

ANALYSIS_FILENAME = "sensor-data-analysis.ipynb"


def analysis_cells() -> list[tuple[str, str]]:
    """Return small runnable steps for local analysis without fitting a model."""
    return [
        (
            "markdown",
            r"""
# Sensor data analysis

Read, check, decode, compare, and chart a local IHV sensor CSV. Run cells in order.
The default range covers January through August 2026. Source CSV files stay unchanged.
This notebook performs descriptive analysis. It does not create forecast targets or fit
models.

Install missing packages in this kernel: `%pip install pandas numpy matplotlib
'polars>=2,<3'`.
The shared helpers live in `sensors/influxdb/sensor_csv_analysis.py`.
The matric response parser lives in `sensors/influxdb/matric_response.py`.
Run in the Sensor Data JupyterHub profile or from an IHV checkout.
No database access or private credentials are needed.

The workflow uses a streaming CSV scan, a filtered Parquet copy, and decoded working
records.
Only previews and hourly aggregates enter Pandas. Full-file channel counts expose
unexpected omissions.
Native tag copies and response aliases cannot give an observation extra weight.
Conflicting exact-time values have no accepted value. Missing hours stay missing.
""",
        ),
        (
            "code",
            r"""
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import json
import os
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
from IPython.display import Image, display

code_roots = (
    Path(os.environ.get("NOTEBOOK_REPO_ROOT", "/opt/ihv")),
    Path.cwd(),
    *Path.cwd().parents,
    Path.home() / "ihv",
)
repo_root = next(
    (
        root
        for root in code_roots
        if (root / "sensors/influxdb/sensor_csv_analysis.py").is_file()
    ),
    None,
)
if repo_root is None:
    raise RuntimeError("Analysis helpers are missing. Use the updated Sensor Data profile.")
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))
from sensors.influxdb import sensor_csv_analysis as analysis  # noqa: E402
""",
        ),
        (
            "markdown",
            r"""
## 1a. Find a saved CSV

In JupyterHub, exports are saved under `/home/jovyan/sensor-exports` (`~/sensor-exports`).
Run the next cell to list CSV files there. This only lists files. It does not read the
data or choose a file. Copy the **relative filename** from its output into `CSV_FILE`
in section 1b. If the list is empty, use the export notebook to save a CSV first.

`EXPORT_DIR` controls which folder is searched. `IHV_SENSOR_EXPORT_DIR` can override
that folder for automated runs. The helper code under `/opt/ihv` is separate from
the CSV files in your persistent Hub volume.
""",
        ),
        (
            "code",
            r"""
IN_JUPYTERHUB = bool(os.environ.get("JUPYTERHUB_SERVICE_PREFIX"))
EXPORT_DIR = (
    Path(os.environ.get("IHV_SENSOR_EXPORT_DIR", Path.home() / "sensor-exports"))
    .expanduser()
    .resolve()
)
exports = sorted(
    path
    for path in EXPORT_DIR.rglob("*.csv")
    if path.is_file()
    and not any(part.startswith(".") for part in path.relative_to(EXPORT_DIR).parts)
)
print(f"CSV folder: {EXPORT_DIR}")
print("Copy one relative filename below into CSV_FILE in the next code cell:")
for path in exports:
    print(f"  {path.relative_to(EXPORT_DIR)} ({path.stat().st_size:,} bytes)")
if not exports:
    print("No CSV files found here. Save an export or specify an absolute path below.")
""",
        ),
        (
            "markdown",
            r"""
## 1b. Choose the CSV and configure the read

Edit the **first line** of the next cell. Keep the filename inside quotes, then run
the cell. For a file from the list above, use its path relative to `EXPORT_DIR`:

```python
CSV_FILE = "your-export-folder/sensor-data.csv"
```

You can also use a full path, for example:

```python
CSV_FILE = "/home/jovyan/sensor-exports/your-export-folder/sensor-data.csv"
```

Replace `your-export-folder` with an actual folder from the list. A relative filename
is resolved inside `EXPORT_DIR`, regardless of the notebook's working directory.
`CSV_PATH` below shows the resolved path. For automated runs, `IHV_SENSOR_CSV` supplies
the filename when `CSV_FILE` is empty. An explicit `CSV_FILE` takes priority.
Hub requires an explicit choice. When running locally with both settings empty, the
default is the repository's `ihv-sensor-data-2026.csv`.

A filename or file size alone does not establish completeness. Check the inventory
and coverage after choosing a CSV.

Set the source path, dates, and optional filters. Start is inclusive. Stop is exclusive.
Dates need explicit UTC offsets. Empty filter tuples include all values.
Block, device, and measurement filters combine with AND. Use
`analysis_channels_only=False`
to retain other raw channels. Their units are not guessed by the decoder.

The default destination is `~/ece514` in JupyterHub and `~/Downloads/ece514` locally.
Charts go in its `charts` directory.
Each run creates new directories. Existing outputs are retained.
A full scan is required even for a short date selection.
Narrow filters reduce the size of the working files, not the input scan.

With `HASH_SOURCE=True`, this cell first reads the entire CSV to calculate its SHA-256.
The next cell then makes two scans for the inventory and filtered copy. Large exports
can take several minutes per step. Each step prints a start and completion message.
`[*]` means a cell is running or queued. A numbered prompt means its execution ended.
Check for a completion message or an error before continuing.
""",
        ),
        (
            "code",
            r"""
CSV_FILE = ""  # EDIT THIS: copy a relative filename from 1a, or use an absolute path.

csv_choice = CSV_FILE.strip() or os.environ.get("IHV_SENSOR_CSV", "").strip()
if not csv_choice:
    if IN_JUPYTERHUB:
        raise ValueError("Set CSV_FILE using the list in 1a, then rerun this cell.")
    csv_choice = str(repo_root / "ihv-sensor-data-2026.csv")
CSV_PATH = Path(csv_choice).expanduser()
if not CSV_PATH.is_absolute():
    CSV_PATH = EXPORT_DIR / CSV_PATH
CSV_PATH = CSV_PATH.resolve()
if not CSV_PATH.is_file():
    raise FileNotFoundError(f"CSV not found: {CSV_PATH}")
print(f"Selected CSV: {CSV_PATH}")
default_output = Path.home() / ("ece514" if IN_JUPYTERHUB else "Downloads/ece514")
OUTPUT_ROOT = (
    Path(os.environ.get("IHV_SENSOR_ANALYSIS_OUTPUT", default_output)).expanduser().resolve()
)
selection = analysis.CsvSelection(
    start="2026-01-01T00:00:00-08:00",
    stop="2026-09-01T00:00:00-07:00",
    blocks=(),
    devices=(),
    measurements=(),
    analysis_channels_only=True,
)
MINIMUM_DAILY_HOURS = 18
THRESHOLD_KPA = -500.0
HASH_SOURCE = True  # Separate full-file read for a reproducible source identity.
BLOCKS_TO_PLOT = ("P", "Cc", "B North", "F", "Ca")
run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
run_dir = OUTPUT_ROOT / "sensor-data-analysis" / run_id
chart_dir = OUTPUT_ROOT / "charts/sensor-data-analysis" / run_id
run_dir.mkdir(parents=True, exist_ok=False)
chart_dir.mkdir(parents=True, exist_ok=False)
source_stat = CSV_PATH.stat()
if HASH_SOURCE:
    print(
        f"Running: hashing {source_stat.st_size / 1e9:.2f} GB of CSV bytes. "
        "The inventory cell waits for this full-file read to finish.",
        flush=True,
    )
source_hash = analysis.sha256_file(CSV_PATH) if HASH_SOURCE else None
print("Completed: configuration and source hash (or hashing disabled).", flush=True)
print(f"Source: {CSV_PATH}\nData: {run_dir}\nCharts: {chart_dir}")
""",
        ),
        (
            "markdown",
            r"""
## 2. Inventory and preserve selected raw records

This step inventories every source channel and writes selected native rows to a working
file.
The table counts observations, not independent sensor events. Examine measurement names
and dates
before interpreting gaps. Counts alone cannot prove that the source export contains
every physical sample.

This cell makes two full CSV scans. It prints a start message immediately and the
tables after both scans finish. The final completion message confirms success.
If an earlier cell still shows `[*]`, this cell can be queued with no output yet.
Rerunning this cell reuses a completed read in this kernel when the source, selection,
run directory, and working file are unchanged. Otherwise it reads again into a fresh
working file. An existing file alone is never treated as a completed read.
""",
        ),
        (
            "code",
            r"""
current_source_stat = CSV_PATH.stat()
read_key = (
    str(CSV_PATH),
    current_source_stat.st_size,
    current_source_stat.st_mtime_ns,
    json.dumps(asdict(selection), sort_keys=True),
    str(run_dir),
)
cached_dataset = globals().get("_completed_dataset")
reuse_read = (
    cached_dataset is not None
    and cached_dataset is globals().get("dataset")
    and globals().get("_completed_read_key") == read_key
)
if reuse_read:
    cached_path = Path(cached_dataset.receipt["working_file"])
    reuse_read = cached_path.is_file() and globals().get("_completed_working_stat") == (
        str(cached_path),
        cached_path.stat().st_size,
        cached_path.stat().st_mtime_ns,
    )
if reuse_read:
    print("Reusing the completed inventory and working copy. No CSV rescan.", flush=True)
else:
    working_path = run_dir / "selected-native.parquet"
    if working_path.exists():
        working_path = run_dir / f"selected-native-{uuid4().hex}.parquet"
    print(
        f"Running: inventory and filtered copy of {current_source_stat.st_size / 1e9:.2f} GB. "
        "Two full CSV scans are required. Tables appear when both finish.",
        flush=True,
    )
    dataset = analysis.read_sensor_csv(CSV_PATH, selection, working_path=working_path)
    _completed_dataset = dataset
    _completed_read_key = read_key
    completed_path = Path(dataset.receipt["working_file"])
    completed_stat = completed_path.stat()
    _completed_working_stat = (
        str(completed_path),
        completed_stat.st_size,
        completed_stat.st_mtime_ns,
    )
print(
    f"Completed: {dataset.receipt['rows_scanned']:,} rows inventoried and "
    f"{dataset.receipt['rows_selected']:,} rows saved to the working copy.",
    flush=True,
)
display(pd.Series(dataset.receipt, name="read_receipt"))
display(dataset.inventory.head(80))
display(
    analysis.to_pandas(
        dataset.raw.select(
            "timestamp",
            "device_name",
            "block",
            "slope",
            "measurement",
            "value",
            "value_type",
            "source_tags_json",
        ),
        limit=12,
    )
)
""",
        ),
        (
            "markdown",
            r"""
## 3. Decode and inspect quality

Soil channels retain separate probe numbers, units, and terrain positions. A zero soil
status flag,
known numeric fault code, or invalid VWC value has no accepted value. Missing status
flags are not proof of health.
The ATMOS decoder uses the repository's weather contract. Interval rainfall reports are
summed after deduplication.

A matric response has two fields: reported potential and temperature. Recorded potential
zeros remain zero.
They do not prove saturation. Recognized framing trailers are checked when checksum
bytes are available.
Missing checksum bytes remain flagged. Parsing does not establish physical accuracy or
calibration.

Early Cc potential is shown as reported kPa, with an explicit assumption flag. Its early
temperature field
is Fahrenheit-like until March 21, 07:52 PDT. Converted values are estimates with
unconfirmed units.
Later integer prefixes lack fractional digits. One-digit prefixes are not reconstructed.
Complete temperature values, estimates, and raw second fields remain separate channels.
Cc's block chart shows potential and independent soil temperature. It omits matric
temperature.
""",
        ),
        (
            "code",
            r"""
decoded_path = run_dir / "decoded-observations.parquet"
analysis.decode_observations(dataset.raw).sink_parquet(
    decoded_path, compression="zstd", engine="streaming"
)
observations = pl.scan_parquet(decoded_path)
quality = analysis.to_pandas(
    observations.group_by("device_name", "channel", "quality", "checksum_status").agg(
        pl.len().alias("logical_rows"), pl.col("accepted_value").count().alias("accepted_rows")
    ),
    limit=None,
)
display(quality.sort_values(["device_name", "channel", "quality"]).head(100))
display(
    analysis.to_pandas(observations.filter(pl.col("quality") != "reported_numeric"), limit=16)
)
""",
        ),
        (
            "markdown",
            r"""
## 4. Aggregate and measure coverage

UTC clock-hour bins contain medians of accepted observations. Rainfall uses sums of
unique interval reports.
Local daily values contain medians of those hourly values and require 18 observed hours
by default.
This gives each observed hour equal weight. It does not fill gaps or carry values
forward.
Pacific local days can have 23 or 25 hours during daylight-saving changes.
These are descriptive clock-hour bins, separate from a forecast protocol's trailing-hour
inputs.
""",
        ),
        (
            "code",
            r"""
hourly, daily, daily_hours, metadata = analysis.aggregate_channels(
    observations, selection, minimum_daily_hours=MINIMUM_DAILY_HOURS
)
gaps = analysis.gap_table(hourly, minimum_hours=2)
coverage = metadata.join(
    pd.DataFrame(
        {
            "observed_hours": hourly.count(),
            "missing_hours": hourly.isna().sum(),
            "plotted_days": daily.count(),
            "minimum_hourly": hourly.min(),
            "maximum_hourly": hourly.max(),
        }
    )
)
display(coverage)
display(gaps.sort_values("missing_hours", ascending=False).head(30))
""",
        ),
        (
            "markdown",
            r"""
## 5. Create charts and save copies

Use the shared plotting functions to build more figures from explicit columns.
Every figure is displayed and saved as PNG and SVG. Ca remains a separate block.
The user reports Goldridge soil, factory calibration, matric probes at about 18 inches,
and quad probes at the same depth with about one metre of horizontal spacing.
Separate locations can reflect real soil differences. Paired differences alone cannot
identify calibration bias.
""",
        ),
        (
            "code",
            r"""
figures = {}


def save_chart(name, figure):
    figure.savefig(chart_dir / f"{name}.png", dpi=160)
    figure.savefig(chart_dir / f"{name}.svg")
    figures[name] = {
        "png": str(chart_dir / f"{name}.png"),
        "svg": str(chart_dir / f"{name}.svg"),
    }
    display(Image(filename=str(chart_dir / f"{name}.png")))
    plt.close(figure)


for block in BLOCKS_TO_PLOT:
    if metadata.block.eq(block).any():
        save_chart(
            block.lower().replace(" ", "_") + "_soil_matric_temperature",
            analysis.plot_block(daily, metadata, block, threshold=THRESHOLD_KPA),
        )

plot_columns = metadata.index[
    metadata.channel.str.startswith("soil_water") | metadata.channel.eq("matric_potential_kpa")
].tolist()
if plot_columns:
    fig, ax = plt.subplots(
        figsize=(14, max(4, len(plot_columns) * 0.16)), layout="constrained"
    )
    ax.imshow(
        daily_hours[plot_columns].T,
        aspect="auto",
        vmin=0,
        vmax=25,
        interpolation="nearest",
        cmap="viridis",
    )
    ticks = np.linspace(0, len(daily_hours) - 1, min(8, len(daily_hours))).astype(int)
    ax.set_xticks(ticks, [daily_hours.index[i].strftime("%b %d") for i in ticks])
    ax.set_yticks(range(len(plot_columns)), plot_columns, fontsize=6)
    ax.set_title("Observed hours per local day: blank periods are not interpolated")
    fig.colorbar(ax.images[0], ax=ax, label="Observed hours")
    save_chart("daily_coverage", fig)
""",
        ),
        (
            "markdown",
            r"""
## 6. Compare probes within blocks

Pairs use simultaneous observed hours. A positive A-minus-B difference means A reads
higher.
Median differences and their spread describe disagreement. They do not distinguish
instrument bias
from placement, soil contact, or soil variation. Start with quad probes on one device.
Change the column selection to compare terrain positions within a block.
""",
        ),
        (
            "code",
            r"""
comparison_tables = []
for block in BLOCKS_TO_PLOT:
    columns = metadata.index[
        metadata.block.eq(block) & metadata.channel.str.startswith("soil_water")
    ].tolist()
    if len(columns) >= 2:
        table = analysis.paired_differences(hourly, columns)
        table["block"] = block
        comparison_tables.append(table)
        save_chart(
            block.lower().replace(" ", "_") + "_probe_comparison",
            analysis.plot_channels(
                daily,
                metadata,
                columns,
                title=f"{block}: separate moisture probes",
                ylabel="% VWC",
            ),
        )
paired = (
    pd.concat(comparison_tables, ignore_index=True) if comparison_tables else pd.DataFrame()
)
display(paired.head(60))
""",
        ),
        (
            "markdown",
            r"""
## 7. Check temperature interpretations

Compare each raw matric second field as Celsius and as Fahrenheit with independent soil
temperatures
in the same block. This is a diagnostic comparison, not a unit correction rule.
The full-season medians can conceal a change. Adjust the date slice to inspect each
suspected phase.
Do not infer units from a single comparison or merge prefix estimates into complete
values.
""",
        ),
        (
            "code",
            r"""
temperature_checks = []
for column in metadata.index[metadata.channel.eq("temperature_second_field_raw")]:
    block = metadata.loc[column, "block"]
    soil_columns = metadata.index[
        metadata.block.eq(block) & metadata.channel.str.startswith("soil_temperature")
    ].tolist()
    if not soil_columns:
        continue
    soil_reference = hourly[soil_columns].median(axis=1)
    candidates = pd.DataFrame(
        {
            "raw_as_C": hourly[column],
            "raw_as_F_converted": (hourly[column] - 32) * 5 / 9,
            "soil_reference_C": soil_reference,
        }
    )
    for candidate in ("raw_as_C", "raw_as_F_converted"):
        pair = candidates[[candidate, "soil_reference_C"]].dropna()
        temperature_checks.append(
            {
                "series": column,
                "interpretation": candidate,
                "paired_hours": len(pair),
                "median_absolute_difference_C": (pair[candidate] - pair.soil_reference_C)
                .abs()
                .median(),
            }
        )
    if block == "Cc":
        fig, ax = plt.subplots(figsize=(12, 4), layout="constrained")
        candidates.resample("D").median().where(
            candidates.resample("D").count() >= MINIMUM_DAILY_HOURS
        ).plot(ax=ax)
        ax.set(title="Cc: competing raw-temperature interpretations", ylabel="C or assumed C")
        save_chart("cc_temperature_interpretations", fig)
display(pd.DataFrame(temperature_checks))
""",
        ),
        (
            "markdown",
            r"""
## 8. Inspect raw excursions

Daily medians hide short spikes. This example opens Cc's March excursion at source
resolution.
Edit the block and dates to inspect any other interval. `number` retains parsed values.
`accepted_value` excludes conflicting keys. Keep quality and raw response fields beside
the plot.
A rapid spike is evidence of an abnormal reading. It does not locate the hardware fault.
""",
        ),
        (
            "code",
            r"""
zoom_start = pd.Timestamp("2026-03-20T00:00:00-07:00")
zoom_stop = pd.Timestamp("2026-03-30T00:00:00-07:00")
zoom = analysis.to_pandas(
    observations.filter(
        (pl.col("block") == "Cc")
        & (pl.col("channel") == "matric_potential_kpa")
        & (pl.col("time") >= zoom_start.to_pydatetime())
        & (pl.col("time") < zoom_stop.to_pydatetime())
    ).sort("time"),
    limit=None,
)
if not zoom.empty:
    zoom["time"] = pd.to_datetime(zoom.time, utc=True).dt.tz_convert(analysis.TZ)
    display(
        zoom.nsmallest(12, "number")[
            ["time", "value", "number", "accepted_value", "quality", "checksum_status"]
        ]
    )
    fig, ax = plt.subplots(figsize=(12, 4), layout="constrained")
    ax.plot(zoom.time, zoom.accepted_value, linestyle="None", marker=".", markersize=1)
    ax.set(
        title="Cc March excursion: source resolution",
        ylabel="Reported kPa",
        xlabel=analysis.TZ,
    )
    save_chart("cc_march_raw_excursion", fig)
""",
        ),
        (
            "markdown",
            r"""
## 9. Compare thresholds and drying trends

Threshold summaries count observed hourly medians at or below each reference value.
Missing hours are outside the denominator. A zero plateau remains recorded data.
The selected reference is -500 kPa. These counts do not establish an optimal irrigation
trigger.
A six-hour slope uses past bins and elapsed time. The 24-hour projection extends that
slope.
It is a descriptive baseline calculation. Future outcomes and model scores are not
computed here.
""",
        ),
        (
            "code",
            r"""
thresholds = analysis.threshold_summary(hourly)
display(thresholds)
matric_columns = metadata.index[metadata.channel.eq("matric_potential_kpa")].tolist()
trends = pd.DataFrame(index=hourly.index)
for column in matric_columns:
    trends[column + "::slope_kpa_per_hour"] = analysis.drying_slopes(hourly[column])
    trends[column + "::projection_24h_kpa"] = (
        hourly[column] + 24 * trends[column + "::slope_kpa_per_hour"]
    )
if matric_columns:
    figure = analysis.plot_channels(
        daily,
        metadata,
        matric_columns,
        title="Reported matric potential across blocks",
        ylabel="kPa",
    )
    figure.axes[0].axhline(THRESHOLD_KPA, ls="--", color="grey")
    save_chart("matric_threshold_comparison", figure)
display(trends.dropna(how="all").tail(12))
""",
        ),
        (
            "markdown",
            r"""
## 10. Compare wetting with weather

Use aligned hourly matric potential and ATMOS rainfall. A rise toward zero can follow
wetting,
but zero values do not prove saturation. Missing rainfall is not treated as zero
rainfall.
This chart shows timing. It does not establish that rainfall caused a change.
""",
        ),
        (
            "code",
            r"""
rain_columns = metadata.index[metadata.channel.eq("precipitation_mm")].tolist()
if matric_columns and rain_columns:
    fig, axes = plt.subplots(2, 1, figsize=(13, 7), sharex=True, layout="constrained")
    for column in matric_columns:
        axes[0].plot(
            hourly.index, hourly[column], label=metadata.loc[column, "block"], linewidth=0.7
        )
    for column in rain_columns:
        axes[1].plot(
            hourly.index,
            hourly[column],
            label=metadata.loc[column, "device_name"],
            linewidth=0.7,
        )
    axes[0].set(title="Matric potential and observed rainfall", ylabel="Reported kPa")
    axes[1].set(ylabel="Hourly interval rainfall sum (mm)", xlabel=analysis.TZ)
    for ax in axes:
        ax.legend(fontsize=8)
        ax.grid(alpha=0.2)
    save_chart("wetting_and_rainfall", fig)
""",
        ),
        (
            "markdown",
            r"""
## 11. Export analysis tables and provenance

Save derived tables and a receipt with source identity, selection, quality policy, and
chart paths.
The selected and decoded Parquet files support further filtering without another CSV
scan.
For example, use `pl.scan_parquet(decoded_path).filter(...)` and
`analysis.to_pandas(...)`.
Set a small preview limit. Collect a full interval only when it fits available memory.
Raw native tags remain in `selected-native.parquet`. Decode quality remains in
`decoded-observations.parquet`.
""",
        ),
        (
            "code",
            r"""
for name, frame in {
    "channel_inventory": dataset.inventory,
    "quality": quality,
    "series_coverage": coverage,
    "gaps": gaps,
    "hourly": hourly,
    "daily": daily,
    "daily_observed_hours": daily_hours,
    "paired_differences": paired,
    "thresholds": thresholds,
    "drying_trends": trends,
    "temperature_checks": pd.DataFrame(temperature_checks),
}.items():
    frame.to_csv(run_dir / f"{name}.csv", index=True)
after = CSV_PATH.stat()
if (source_stat.st_size, source_stat.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
    raise RuntimeError("Source changed during analysis. These results need a fresh read.")
manifest = {
    "read": dataset.receipt,
    "selection": asdict(selection),
    "source_sha256": source_hash,
    "source_stat_unchanged_after_analysis": True,
    "minimum_daily_hours": MINIMUM_DAILY_HOURS,
    "threshold_kpa": THRESHOLD_KPA,
    "timezone": analysis.TZ,
    "hourly_bins": "UTC [h,h+1h)",
    "gap_interpolation": False,
    "rainfall": "sum unique interval reports",
    "models_fitted": 0,
    "Cc_early_potential": "first field as reported kPa, assumption flagged",
    "Cc_early_temperature": "unconfirmed F-like conversion in estimate channel only",
    "libraries": {"pandas": pd.__version__, "polars": pl.__version__, "numpy": np.__version__},
    "helper_sha256": {
        name: analysis.sha256_file(repo_root / "sensors/influxdb" / name)
        for name in (
            "sensor_csv_analysis.py",
            "matric_response.py",
            "sensor_notebook_sources.py",
        )
    },
    "charts": figures,
}
(run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(
    f"Saved {len(figures)} figures as PNG and SVG. Source CSV unchanged.\n"
    f"Receipt: {run_dir / 'manifest.json'}"
)
""",
        ),
    ]
