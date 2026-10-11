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
After a kernel restart, run the earlier code cells again before continuing. Saved
tables and execution numbers do not restore Python variables in the new kernel.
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

**Reading the code.** `#` starts a comment. Python ignores the rest of that line.
`=` assigns a value, while `==` compares values. Indented lines belong to the preceding
`if`, `for`, or `def` block. Parentheses let a command span several lines.
`object.method(...)` calls a function attached to an object. Named arguments such as
`limit=12` state which setting receives a value.

**Installation command.** `%pip` installs into the current notebook kernel's environment.
Run the command in a code cell only if packages are missing.
The quoted requirement `'polars>=2,<3'` permits Polars 2 releases and excludes Polars 3.

**Imports and paths.** `import pandas as pd` gives a module a short alias.
`Path(...)` represents a filesystem path, and `/` joins path components.
`next(generator, None)` returns the first matching helper folder or `None`.
The generator checks candidates in order without building another list.
`*Path.cwd().parents` expands the parent directories into that search tuple.
`sys.path.insert(0, ...)` makes the chosen helper folder the first import search location.
The `# noqa: E402` comments tell Ruff that these imports intentionally follow path setup.

Native tag copies and response aliases cannot give an observation extra weight.
Conflicting exact-time values have no accepted value. Missing hours stay missing.
""",
        ),
        (
            "code",
            r"""
# Standard-library tools handle paths, timestamps, settings, and JSON receipts.
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import json
import os
import sys

# Short aliases keep plotting and table expressions readable.
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import polars as pl
from IPython.display import Image, display

# Search the persistent Hub helper overlay before the image or local checkout.
code_roots = (
    Path.home() / ".ihv-analysis-runtime",
    Path(os.environ.get("NOTEBOOK_REPO_ROOT", "/opt/ihv")),
    Path.cwd(),
    # The * expands each parent directory into this tuple of candidate folders.
    *Path.cwd().parents,
    Path.home() / "ihv",
)
# Take the first folder containing the cache helper. None means no match.
repo_root = next(
    (
        root
        for root in code_roots
        if (root / "sensors/influxdb/sensor_csv_analysis_cache.py").is_file()
    ),
    None,
)
if repo_root is None:
    raise RuntimeError("Analysis helpers are missing. Use the updated Sensor Data profile.")
# Let Python import the sensors package from the chosen helper folder.
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))
from sensors.influxdb import sensor_csv_analysis as analysis  # noqa: E402
from sensors.influxdb.sensor_csv_analysis_cache import AnalysisCache  # noqa: E402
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

**Syntax in the next cell.** `os.environ.get(name, default)` reads an environment variable
or uses the default. `.expanduser()` expands `~`, and `.resolve()` produces an absolute path.
`rglob("*.csv")` searches this folder and its subfolders for matching filenames.
`sorted(...)` puts the results in a stable order. `any(...)` detects a hidden path component.
`f"...{expression}..."` inserts a calculated value into a string.
The `:,` format in `{path.stat().st_size:,}` adds thousands separators to the byte count.
The expected output is a file list, not a data preview.
""",
        ),
        (
            "code",
            r"""
# The Hub sets this environment variable. A nonempty value becomes True.
IN_JUPYTERHUB = bool(os.environ.get("JUPYTERHUB_SERVICE_PREFIX"))
# Expand ~ to your home folder and resolve the folder to an absolute path.
EXPORT_DIR = (
    Path(os.environ.get("IHV_SENSOR_EXPORT_DIR", Path.home() / "sensor-exports"))
    .expanduser()
    .resolve()
)
# Search subfolders for CSV files and skip hidden folders or filenames.
exports = sorted(
    path
    for path in EXPORT_DIR.rglob("*.csv")
    if path.is_file()
    and not any(part.startswith(".") for part in path.relative_to(EXPORT_DIR).parts)
)
print(f"CSV folder: {EXPORT_DIR}")
print("Copy one relative filename below into CSV_FILE in the next code cell:")
# stat() reads file metadata, so listing sizes does not scan CSV contents.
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
Each chart run creates new directories. Preparation uses a persistent cache under
`OUTPUT_ROOT/sensor-analysis-cache`, shared across kernel restarts and chart runs.
The first preparation converts the CSV in one streaming pass. Inventory, selections,
daily decoding, and hourly/daily summaries then use Parquet and saved tables.
Completed stages have receipts; unfinished attempts are not reused. Decoding resumes
at the first unfinished UTC day. Exact-time duplicates, aliases, and faults stay together.

`HASH_SOURCE=False` avoids a separate full-file checksum read. Set it to `True` when
you need a SHA-256; that hash is also cached. Cache identity checks resolved source
path, size, modification/change times, inode, settings, and relevant code versions.
Edits that preserve all those source attributes cannot be detected without reading
the bytes. A new export or changed settings automatically selects the appropriate cache.
Changing chart blocks or the matric reference does not repeat preparation.

With `BACKGROUND_PREPROCESS=True`, cell 8 follows a detached worker's saved log.
Interrupting its wait or restarting the kernel leaves the worker running while the
Hub server is running. Rerun cells 2, 4, 6, and 8 to reconnect. If the Hub server stops,
the worker stops too, and completed stages are reused on the next run.
Large first-time exports can still take minutes. Progress reports completed decode
batches and a heartbeat every 15 seconds during longer stages.
`[*]` means a cell is running or queued. A numbered prompt means its execution ended.
Check for a completion message or an error before continuing.

**Configuration syntax.** `CSV_FILE.strip()` removes spaces at the ends of the filename.
`a or b` uses `b` when `a` is empty here. `True` and `False` are Boolean settings.
A tuple groups values: `blocks=()` includes all blocks, while `blocks=("P",)` selects P.
The comma is required for a tuple with one item. `None` means no value has been supplied.
`start=` and `stop=` are named arguments to `CsvSelection`.
The offsets `-08:00` and `-07:00` account for Pacific standard and daylight time.

`strftime("%Y%m%dT%H%M%SZ")` formats UTC year, month, day, hour, minute, and second.
`uuid4().hex[:8]` takes the first eight characters of a random identifier.
`mkdir(parents=True, exist_ok=False)` creates missing parents and rejects an existing run
folder.
`lambda message: ...` is a small callback that the cache calls with progress text.
`flush=True` sends that text to notebook output immediately.
The expected output lists the chosen CSV, persistent cache, and new result folders.
""",
        ),
        (
            "code",
            r"""
CSV_FILE = ""  # EDIT THIS: copy a relative filename from 1a, or use an absolute path.

# Remove surrounding spaces. Use the environment choice only if CSV_FILE is empty.
csv_choice = CSV_FILE.strip() or os.environ.get("IHV_SENSOR_CSV", "").strip()
if not csv_choice:
    if IN_JUPYTERHUB:
        raise ValueError("Set CSV_FILE using the list in 1a, then rerun this cell.")
    csv_choice = str(repo_root / "ihv-sensor-data-2026.csv")
# Resolve relative filenames under sensor-exports, not under the helper repository.
CSV_PATH = Path(csv_choice).expanduser()
if not CSV_PATH.is_absolute():
    CSV_PATH = EXPORT_DIR / CSV_PATH
CSV_PATH = CSV_PATH.resolve()
if not CSV_PATH.is_file():
    raise FileNotFoundError(f"CSV not found: {CSV_PATH}")
print(f"Selected CSV: {CSV_PATH}")
# Keep derived files on the persistent Hub volume or in local Downloads/ece514.
default_output = Path.home() / ("ece514" if IN_JUPYTERHUB else "Downloads/ece514")
OUTPUT_ROOT = (
    Path(os.environ.get("IHV_SENSOR_ANALYSIS_OUTPUT", default_output)).expanduser().resolve()
)
# Named settings define which records enter analysis. Empty tuples mean no filter.
selection = analysis.CsvSelection(
    # Include January 1 and exclude September 1, with the correct Pacific UTC offsets.
    start="2026-01-01T00:00:00-08:00",
    stop="2026-09-01T00:00:00-07:00",
    blocks=(),
    devices=(),
    measurements=(),
    analysis_channels_only=True,
)
# A daily median needs this many observed hourly bins. Missing bins stay missing.
MINIMUM_DAILY_HOURS = 18
# This reference appears on plots. It does not select a new preparation cache.
THRESHOLD_KPA = -500.0
HASH_SOURCE = False  # Optional full-file SHA-256, cached after its first successful read.
BACKGROUND_PREPROCESS = True  # Worker survives notebook interrupts and kernel restarts.
# Choose chart blocks separately from the raw-data selection above.
BLOCKS_TO_PLOT = ("P", "Cc", "B North", "F", "Ca")
# A UTC timestamp plus eight random hex characters gives this chart run a new folder.
run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
run_dir = OUTPUT_ROOT / "sensor-data-analysis" / run_id
chart_dir = OUTPUT_ROOT / "charts/sensor-data-analysis" / run_id
# Create parent folders as needed, but reject an existing run folder.
run_dir.mkdir(parents=True, exist_ok=False)
chart_dir.mkdir(parents=True, exist_ok=False)
# Record source metadata now for the final unchanged-source check.
source_stat = CSV_PATH.stat()
# Construct the cache manager. The callback prints status immediately.
cache = AnalysisCache(
    CSV_PATH,
    OUTPUT_ROOT / "sensor-analysis-cache",
    progress=lambda message: print(message, flush=True),
)
source_hash = None  # Preparation supplies the optional cached hash in cell 8.
print("Completed: configuration. No CSV scan yet.", flush=True)
print(f"Persistent cache: {cache.directory}")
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

This cell prepares the inventory, selection, decoded days, and summary cache.
The first CSV conversion needs one full scan. Later stages and reruns use that cache.
It prints ongoing status and tables when preparation finishes.
If an earlier cell still shows `[*]`, this cell can be queued with no output yet.
Rerunning this cell reconnects to a running preparation or validates completed caches.
Saved receipts allow reuse in a new kernel. An existing file without a valid receipt
is never treated as a completed stage. Older unregistered working files remain intact.

**Commands and result.** `globals()` contains variables defined in this kernel.
The opening guard raises an error if required setup is missing.
`cache.prepare(...)` builds missing stages or validates saved completion receipts.
`cache.read(selection)` then opens selected native records and inventory tables.
`dataset.raw` is a Polars lazy query. It describes work without loading the full table.
`.select(...)` chooses columns. `analysis.to_pandas(..., limit=12)` collects a small preview.
`display(...)` renders a table. `.head(80)` limits displayed inventory rows.
`pd.Series(...)` presents the receipt as a labelled, one-dimensional table.
Expect progress messages, a completion receipt, channel counts, and 12 sample rows.
""",
        ),
        (
            "code",
            r"""
# Fail early if setup variables are missing in this kernel.
if any(name not in globals() for name in ("CSV_PATH", "selection", "cache", "analysis")):
    raise RuntimeError(
        "Setup is missing in this kernel. Run the imports, CSV list, and configuration "
        "cells (2, 4, and 6), then rerun this inventory cell (8). Saved notebook "
        "outputs do not restore variables after a kernel restart."
    )
# Prepare or reuse all disk stages. Background mode follows a detached worker log.
source_hash = cache.prepare(
    selection,
    minimum_daily_hours=MINIMUM_DAILY_HOURS,
    hash_source=HASH_SOURCE,
    background=BACKGROUND_PREPROCESS,
)
# Open the selected native Parquet through a lazy query, plus the saved inventory.
dataset = cache.read(selection)
print(
    f"Completed: {dataset.receipt['rows_scanned']:,} rows inventoried and "
    f"{dataset.receipt['rows_selected']:,} rows saved to the working copy.",
    flush=True,
)
# Show the completion receipt and a bounded inventory/sample preview.
display(pd.Series(dataset.receipt, name="read_receipt"))
display(dataset.inventory.head(80))
display(
    # Select just these columns, then collect at most 12 rows into Pandas.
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

Run cells 2, 4, 6, and 8 first in the current kernel. After a kernel restart, select
this code cell and use **Run > Run All Above Cells**, wait for cell 8's completion
message, then run this cell. This restores setup and reuses completed stages on disk.
Saved inventory tables alone do not restore Python variables.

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

**Commands and syntax.** `observations, decoded_paths = ...` unpacks two returned values.
The observations remain lazy, and the paths identify saved daily Parquet files.
`.group_by(...).agg(...)` combines rows with the same device, channel, and quality flags.
`pl.len()` counts all rows in a group. `pl.col("accepted_value").count()` counts non-null
values.
`.alias(...)` names the resulting column. `!=` means unequal, so the last filter selects
rows outside the ordinary numeric quality category.
`limit=None` collects the whole grouped quality table, whose rows represent groups rather
than raw samples.
`.sort_values(...)` orders the Pandas result for inspection.
Expect counts by quality category and a bounded sample of flagged records.
""",
        ),
        (
            "code",
            r"""
# Saved output is not kernel state. Check that inventory setup exists first.
if any(name not in globals() for name in ("cache", "dataset", "analysis", "pl")):
    raise RuntimeError(
        "Setup and inventory are missing in this kernel. Run cells 2, 4, 6, and 8 "
        "in order (Run > Run All Above Cells), wait for the inventory completion "
        "message, then rerun this decode cell (10). Saved notebook outputs do not "
        "restore variables after a kernel restart."
    )
# Restore completed daily decoding and retain a lazy view across the daily files.
observations, decoded_paths = cache.decode(dataset)
print(f"Completed: restored {len(decoded_paths)} decoded daily files.", flush=True)
# Count all logical rows and accepted non-null values within each quality group.
quality = analysis.to_pandas(
    observations.group_by("device_name", "channel", "quality", "checksum_status").agg(
        pl.len().alias("logical_rows"), pl.col("accepted_value").count().alias("accepted_rows")
    ),
    limit=None,
)
display(quality.sort_values(["device_name", "channel", "quality"]).head(100))
display(
    # Inspect a small sample outside the ordinary reported_numeric quality category.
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

**Table syntax.** A DataFrame is a table with labelled rows and columns.
These summary tables use timestamps as row indexes and sensor series as columns.
The four names on the left of `cache.aggregate(...)` unpack hourly values, daily values,
daily observed-hour counts, and series metadata.
`.count()` counts nonmissing values per column. `.isna()` marks missing values,
and `.sum()` counts those marks. `.min()` and `.max()` report observed ranges.
`metadata.join(...)` matches series names in the indexes, rather than matching row positions.
`ascending=False` orders gaps from longest to shortest.
Expect a coverage table and the 30 longest gaps.
""",
        ),
        (
            "code",
            r"""
# Restore summary tables. The assignment unpacks four returned objects.
hourly, daily, daily_hours, metadata = cache.aggregate(
    observations, decoded_paths, selection, minimum_daily_hours=MINIMUM_DAILY_HOURS
)
# Report runs of at least two missing hourly bins for each series.
gaps = analysis.gap_table(hourly, minimum_hours=2)
# Align per-series counts and ranges with metadata by the shared series index.
coverage = metadata.join(
    pd.DataFrame(
        {
            # count() excludes missing values. isna().sum() counts them.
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

**Chart commands.** `def save_chart(name, figure):` defines a function for repeated use.
A dictionary such as `figures[name] = {...}` stores file paths under a chart name.
`savefig(..., dpi=160)` saves a PNG at 160 dots per inch. The SVG copy keeps vector geometry.
`Image(filename=...)` displays the saved PNG. `plt.close(...)` releases the figure afterward.
The `for` loop calls this function for each selected block with available series.

**Coverage image syntax.** `.eq(...)` tests equality for each series.
`|` combines masks with OR, and `metadata.index[mask]` selects matching series names.
`.tolist()` turns that index into a Python list. `.T` transposes the day-by-series table.
`imshow(...)` maps each observed-hour count to a color, using a fixed 0-to-25 range.
`aspect="auto"` fits the image to the axes. `interpolation="nearest"` avoids smoothing the
cells.
`np.linspace(...)` selects evenly spaced tick positions, and `.astype(int)` makes integer
indexes.
The color bar shows observed hours, rather than moisture or matric potential.
""",
        ),
        (
            "code",
            r"""
# Record each chart path for the final manifest.
figures = {}


# Define one reusable save/display step for every Matplotlib figure.
def save_chart(name, figure):
    # PNG is a raster image. SVG preserves vector lines and text for later editing.
    figure.savefig(chart_dir / f"{name}.png", dpi=160)
    figure.savefig(chart_dir / f"{name}.svg")
    figures[name] = {
        "png": str(chart_dir / f"{name}.png"),
        "svg": str(chart_dir / f"{name}.svg"),
    }
    display(Image(filename=str(chart_dir / f"{name}.png")))
    # Release the figure after display so repeated plots do not accumulate in memory.
    plt.close(figure)


# Only chart blocks that have at least one series in the selected data.
for block in BLOCKS_TO_PLOT:
    if metadata.block.eq(block).any():
        save_chart(
            block.lower().replace(" ", "_") + "_soil_matric_temperature",
            analysis.plot_block(daily, metadata, block, threshold=THRESHOLD_KPA),
        )

# Use a Boolean mask to select moisture and matric series for the coverage image.
plot_columns = metadata.index[
    metadata.channel.str.startswith("soil_water") | metadata.channel.eq("matric_potential_kpa")
].tolist()
if plot_columns:
    fig, ax = plt.subplots(
        figsize=(14, max(4, len(plot_columns) * 0.16)), layout="constrained"
    )
    # Transpose: one image row per sensor series, one column per local day.
    ax.imshow(
        daily_hours[plot_columns].T,
        aspect="auto",
        vmin=0,
        vmax=25,
        interpolation="nearest",
        cmap="viridis",
    )
    # Place up to eight evenly spaced date labels, using integer positions.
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

**Selection and table commands.** `&` combines Boolean masks with AND.
Here a series must belong to the chosen block and start with `soil_water`.
`len(columns) >= 2` requires at least two probes for a comparison.
`.append(table)` adds a result to a list, and `pd.concat(...)` combines those results.
`ignore_index=True` gives the combined table a new sequential row index.
The expression `result if condition else fallback` chooses an empty table when no pairs exist.
`replace(" ", "_")` makes chart filenames easier to use in commands.
Expect one probe chart per eligible block and a table of paired disagreements.
""",
        ),
        (
            "code",
            r"""
# Accumulate one pair-comparison table per block that has at least two probes.
comparison_tables = []
for block in BLOCKS_TO_PLOT:
    columns = metadata.index[
        metadata.block.eq(block) & metadata.channel.str.startswith("soil_water")
    ].tolist()
    if len(columns) >= 2:
        # The helper compares paired observed hours, without filling missing readings.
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
# Combine the tables into one result. An empty selection produces an empty DataFrame.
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

**Temperature syntax.** `.loc[column, "block"]` reads metadata by row and column label.
`.median(axis=1)` takes a median across soil probes for each hourly row.
The Fahrenheit candidate uses `(F - 32) * 5 / 9`. It tests an interpretation without
changing raw data.
`candidates[[candidate, "soil_reference_C"]]` selects two columns.
`.dropna()` keeps only paired hours with both values present.
`.abs().median()` gives the median absolute disagreement in Celsius.
`.resample("D")` groups timestamps by calendar day in the index's timezone.
`.where(counts >= MINIMUM_DAILY_HOURS)` leaves insufficiently observed days missing.
Expect comparison scores and a Cc chart of the competing temperature interpretations.
""",
        ),
        (
            "code",
            r"""
# Compare two possible interpretations of the raw second field with nearby soil probes.
temperature_checks = []
for column in metadata.index[metadata.channel.eq("temperature_second_field_raw")]:
    block = metadata.loc[column, "block"]
    soil_columns = metadata.index[
        metadata.block.eq(block) & metadata.channel.str.startswith("soil_temperature")
    ].tolist()
    # Skip a matric series when its block has no independent soil temperature series.
    if not soil_columns:
        continue
    # axis=1 takes the median across soil probes at each timestamp.
    soil_reference = hourly[soil_columns].median(axis=1)
    candidates = pd.DataFrame(
        {
            "raw_as_C": hourly[column],
            # Apply Celsius = (Fahrenheit - 32) * 5/9 as a competing interpretation.
            "raw_as_F_converted": (hourly[column] - 32) * 5 / 9,
            "soil_reference_C": soil_reference,
        }
    )
    for candidate in ("raw_as_C", "raw_as_F_converted"):
        # Keep only hours where both the candidate and soil reference are present.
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
        # Plot daily medians only where each column has enough observed hours.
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

**Interval filter syntax.** `pl.col(...)` refers to a Polars column expression.
Each comparison is in parentheses before `&` joins the conditions.
`>= zoom_start` includes the start, and `< zoom_stop` excludes the end.
`.sort("time")` orders records before collection. This short interval uses `limit=None`.
`.to_pydatetime()` passes a timezone-aware Python datetime to the filter.
`pd.to_datetime(..., utc=True).dt.tz_convert(...)` displays the same instants in local time.
`.nsmallest(12, "number")` shows the 12 most negative parsed readings.
`linestyle="None", marker="."` plots separate dots, without lines across missing records.
Expect the extreme raw responses and a plot at the original sampling resolution.
""",
        ),
        (
            "code",
            r"""
# Use explicit timezone offsets for this local interval. Stop remains exclusive.
zoom_start = pd.Timestamp("2026-03-20T00:00:00-07:00")
zoom_stop = pd.Timestamp("2026-03-30T00:00:00-07:00")
# Filter the lazy decoded data before collecting this short interval into memory.
zoom = analysis.to_pandas(
    observations.filter(
        (pl.col("block") == "Cc")
        # & combines column conditions element by element. Parenthesize each comparison.
        & (pl.col("channel") == "matric_potential_kpa")
        & (pl.col("time") >= zoom_start.to_pydatetime())
        & (pl.col("time") < zoom_stop.to_pydatetime())
    ).sort("time"),
    limit=None,
)
if not zoom.empty:
    # Interpret timestamps in UTC, then display the same instants in Pacific time.
    zoom["time"] = pd.to_datetime(zoom.time, utc=True).dt.tz_convert(analysis.TZ)
    display(
        # Show the 12 most negative parsed values with the original response and flags.
        zoom.nsmallest(12, "number")[
            ["time", "value", "number", "accepted_value", "quality", "checksum_status"]
        ]
    )
    fig, ax = plt.subplots(figsize=(12, 4), layout="constrained")
    # Dots show individual accepted records without connecting across missing samples.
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

**Trend and plot commands.** `pd.DataFrame(index=hourly.index)` starts a table on the same
time grid.
Assigning `trends[new_name] = ...` adds a column aligned to that grid.
The projection uses `current_kPa + 24 * slope_kPa_per_hour`.
Multiplying hours by kPa/hour yields a change in kPa. It assumes that the past slope continues.
`figure.axes[0]` selects the first plot axis. `.axhline(...)` draws a horizontal reference.
`ls="--"` gives the line a dashed style.
`.dropna(how="all")` removes rows where every trend is missing, and `.tail(12)` previews
the end.
Expect threshold counts, a cross-block matric chart, and recent slope/projection values.
""",
        ),
        (
            "code",
            r"""
# Summarize observed hours at or below each reference threshold.
thresholds = analysis.threshold_summary(hourly)
display(thresholds)
matric_columns = metadata.index[metadata.channel.eq("matric_potential_kpa")].tolist()
# Use the same hourly index so computed slopes and projections stay time-aligned.
trends = pd.DataFrame(index=hourly.index)
for column in matric_columns:
    # Estimate kPa/hour from past bins, then extend that slope for 24 hours.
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
    # Add the chosen horizontal reference to the first plot axis.
    figure.axes[0].axhline(THRESHOLD_KPA, ls="--", color="grey")
    save_chart("matric_threshold_comparison", figure)
# Remove entirely empty rows for this preview, then show the last 12 remaining rows.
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

**Figure syntax.** `plt.subplots(2, 1)` creates two rows and one column of axes.
`fig` represents the whole figure, while `axes[0]` and `axes[1]` represent its panels.
`sharex=True` aligns their time axes. `layout="constrained"` makes room for titles and labels.
`ax.plot(x, y, label=...)` adds one series. `.legend(...)` displays its label.
`.grid(alpha=0.2)` adds a grid with low opacity.
The opening `if` skips the figure when either required channel group is absent.
Expect matric potential above rainfall, with separate units and a shared timeline.
""",
        ),
        (
            "code",
            r"""
# Select rainfall channels from the metadata rather than guessing device names.
rain_columns = metadata.index[metadata.channel.eq("precipitation_mm")].tolist()
if matric_columns and rain_columns:
    # Two stacked axes share the time scale, while retaining different y-axis units.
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
    # Label every plotted series and add a faint grid to both panels.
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
For example, use `observations.filter(...)` and
`analysis.to_pandas(...)`.
Set a small preview limit. Collect a full interval only when it fits available memory.
Raw native tags remain in the working Parquet file named in `dataset.receipt["working_file"]`.
Decode quality remains in
the daily Parquet files listed in `decoded_paths`.

**Save commands and receipt syntax.** `{name: frame, ...}` maps output names to tables.
`.items()` yields each name/table pair for the loop. `.to_csv(..., index=True)` includes
row labels,
such as timestamps, in each derived CSV. Existing derived files in this run folder can be
replaced
when this cell is rerun. The source CSV is not a save destination.
`stat().st_size` and `stat().st_mtime_ns` supply size and modification time for the final
check.
That metadata check does not compare every source byte. Enable `HASH_SOURCE` for a
recorded input checksum.

`asdict(selection)` turns the settings dataclass into a dictionary.
`[str(path) for path in decoded_paths]` builds a JSON-ready list of filenames.
The dictionary comprehension under `helper_sha256` records a hash for each listed helper file.
`json.dumps(..., indent=2)` formats the receipt as readable JSON text.
`.write_text(...)` saves it, and `"\n"` adds a final newline.
Expect derived CSV tables and `manifest.json`, plus the number of saved chart pairs.
""",
        ),
        (
            "code",
            r"""
# Pair output filenames with tables, then save each table with its time/series index.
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
# Compare source size and modification time with their configuration-time values.
after = CSV_PATH.stat()
if (source_stat.st_size, source_stat.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
    raise RuntimeError("Source changed during analysis. These results need a fresh read.")
# Record input identity, settings, quality assumptions, library versions, and chart paths.
manifest = {
    "read": dataset.receipt,
    "decoded_files": [str(path) for path in decoded_paths],
    # Convert the selection dataclass into ordinary dictionary values for JSON.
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
    # Hash the small helper source files to identify the code used for this analysis.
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
# indent=2 makes JSON readable. Add a final newline for text-file tools.
(run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(
    f"Saved {len(figures)} figures as PNG and SVG. Source CSV unchanged.\n"
    f"Receipt: {run_dir / 'manifest.json'}"
)
""",
        ),
    ]
