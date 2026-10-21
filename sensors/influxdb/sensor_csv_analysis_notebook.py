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
Source selection, statistics, and plots live in `sensors/influxdb/sensor_csv_analysis.py`.
Row decoding and quality flags live in `sensors/influxdb/sensor_csv_decoding.py`.
The matric response parser lives in `sensors/influxdb/matric_response.py`.
Run in the Sensor Data JupyterHub profile or from an IHV checkout.
No database access or private credentials are needed.

The workflow uses a streaming CSV scan, a filtered Parquet copy, and decoded working
records.
Only previews and hourly aggregates enter Pandas. Full-file channel counts expose
unexpected omissions.

## Tools used in this notebook

JupyterLab is the editor and output viewer. The Python kernel runs the code and holds
variables in memory. Saved files survive a kernel restart, but those variables do not.
The libraries below run inside that kernel unless the cache starts its background worker.

| Tool | Role here |
| --- | --- |
| Polars (`pl`) | Query large datasets with lazy expressions and streaming execution. |
| Pandas (`pd`) | Handle previews, timestamp indexes, and smaller summary tables. |
| NumPy (`np`) | Perform array operations and place evenly spaced chart labels. |
| Matplotlib (`plt`) | Create figures, axes, lines, coverage images, and PNG/SVG files. |
| IPython display tools | Render tables and saved chart images in notebook output. |
| Python standard library | Manage paths, timezones, settings, run names, and JSON receipts. |
| Shared analysis helper (`analysis`) | Decode, check, aggregate, compare, and plot sensors. |
| Persistent cache (`AnalysisCache`) | Save, restore, or resume preparation stages. |
| Matric response parser | Parse response fields and framing inside the shared decoder. |

**Why use both Polars and Pandas?** The raw export can be larger than available memory.
Polars builds lazy queries so selection and grouping can happen before results are collected.
Streaming execution processes data in batches where supported.
Pandas provides convenient tools once results are small enough to work with in memory.
The notebook uses Pandas for previews, hourly/daily summaries, and comparison tables.
It does not load the whole raw CSV into a Pandas DataFrame.

**How the tools connect.** The cache converts the CSV to native Parquet once.
Polars selects and decodes records through the shared helpers, with daily checkpoints.
The cache saves hourly/daily summaries for Pandas, and Matplotlib charts those summaries.
IPython displays the results. Changing plot choices does not require another raw CSV scan.

**Files and formats.** CSV is the original text export. Parquet is the compressed,
column-based working format used for repeated queries.
JSON records settings and completion receipts. PNG stores raster chart images,
while SVG preserves vector geometry. These are file formats, not additional Python libraries.
The source CSV stays unchanged. Query speed and cache reuse do not establish sensor accuracy
or prove that an export contains every physical sample.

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
the CSV files in our persistent Hub volume.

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

We can also use a full path, for example:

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
we need a SHA-256; that hash is also cached. Cache identity checks resolved source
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
We report Goldridge soil, factory calibration, matric probes at about 18 inches,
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
            "sensor_csv_decoding.py",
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
        (
            "markdown",
            r"""
## 12. Clean data without losing the evidence

The workflow above already creates analytical values under explicit rules.
The source CSV stays unchanged. Cleaning decisions belong in a derived table,
with the raw value and the reason for exclusion retained for review.

### What the shared decoder already does

It parses timestamps as UTC and selects the configured interval and channels.
Malformed timestamps appear in the inventory's `invalid_timestamps` count.
They cannot match the selected date interval, so review that count before proceeding.

The decoder collapses native tag copies and matric response aliases into logical observations.
Its logical key contains device, measurement, and exact timestamp.
Conflicting values or block/slope metadata leave `accepted_value` missing.
`source_rows` records how many native rows contributed to the logical key.
A single raw response can yield several decoded channels.
Decoded-channel counts therefore need not equal native-row counts.

For supported numeric channels, it rejects nonfinite numbers and known numeric fault codes.
Soil values at a device/time with a zero or conflicting status flag are excluded.
Soil water content outside 0 to 100 percent VWC is excluded.
Missing status flags do not establish sensor health.
Matric parsing retains complete readings, estimates, and raw temperature fields separately.
Missing checksum bytes remain flagged. Recorded matric zeros remain zeros.
A zero value does not prove saturation, and a parsed number does not prove physical accuracy.

`number` holds the parsed channel value, where available.
`accepted_value` holds the value used by the shared aggregations.
Inspect `quality`, `checksum_status`, and the raw `value` alongside both columns.
The -500 kPa reference is a threshold for comparison, not an outlier-removal rule.
Differences between nearby probes are evidence to investigate, not grounds for equalizing them.
A proposed unit correction or additional exclusion needs a reason and a recorded interval.
Keep uncertain values visible until the evidence supports that decision.

### Inspect a small decoded slice and its exclusions

These are optional examples. Copy each fenced block into a new code cell when needed.
Run the original setup and preparation through section 4 first.
The examples query cached decoded Parquet or existing summary tables.
They do not scan the CSV again or alter the preparation cache.
Use section 5 first if we want to save the optional chart in the next section.

```python
# Build a lazy view of soil-water channels in two blocks. No full table is collected.
soil_slice = observations.filter(
    pl.col("block").is_in(["P", "Cc"])
    & pl.col("channel").str.starts_with("soil_water")
).select(
    "time", "device_name", "block", "slope", "channel", "unit",
    "value", "number", "accepted_value", "quality", "checksum_status",
)
display(analysis.to_pandas(soil_slice, limit=20))

# Summarize all selected rows before collecting the small grouped result.
cleaning_audit = soil_slice.group_by("device_name", "channel", "quality").agg(
    pl.len().alias("logical_rows"),
    pl.col("accepted_value").count().alias("accepted_rows"),
    pl.col("accepted_value").null_count().alias("excluded_rows"),
)
display(analysis.to_pandas(cleaning_audit, limit=None))

# Keep a separate lazy view for accepted values. Preserve soil_slice for the audit.
clean_rows = soil_slice.filter(pl.col("accepted_value").is_not_null())
display(analysis.to_pandas(clean_rows, limit=20))
```

`.filter(...)` chooses rows and `.select(...)` chooses columns.
`.is_in(...)` accepts either listed block. `&` requires both block and channel conditions.
`.count()` excludes null values, while `.null_count()` counts exclusions.
`clean_rows` follows the decoder's acceptance policy. It is not a new calibration check.
An empty result can mean the selected data contains no matching channels.
Keep a preview limit when collecting observations. A grouped table can still be large
if we group on high-cardinality fields such as exact timestamps.

### Inspect missingness and apply a stricter coverage rule to a copy

```python
# Counts cover the configured hourly grid, separately for each sensor series.
missing_summary = pd.DataFrame({
    "observed_hours": hourly.count(),
    "missing_hours": hourly.isna().sum(),
    "missing_fraction": hourly.isna().mean(),
})
display(missing_summary.sort_values("missing_fraction", ascending=False).head(20))

# Example stricter rule: require 20 observed hours rather than the default 18.
# This masks more days without changing daily, daily_hours, or the cache.
strict_daily = daily.copy().where(daily_hours >= 20)
display(strict_daily.head())
```

`.isna()` marks missing cells. Taking the mean of those Boolean marks gives a fraction.
Missing can mean no reading, a decoder exclusion, or insufficient daily coverage.
Use the quality and gap tables to distinguish those causes.
`.where(condition)` retains matching cells and makes other cells missing.
It cannot recover days already excluded by the configured daily rule.
A lower coverage requirement needs summaries recomputed with that explicit setting.

Do not replace missing moisture, temperature, or rainfall with zero.
A blanket `dropna()` on a table with many sensors keeps only times observed by every sensor.
For comparisons, select the relevant pair first, then remove missing pairs.
Interpolation or forward filling creates derived estimates and needs a separate policy.
It can conceal outages or cross a real wetting event. The default workflow leaves gaps visible.
""",
        ),
        (
            "markdown",
            r"""
## 13. Manipulate tables for different questions

`observations` is a lazy table in long form: one decoded channel per logical record.
`hourly` and `daily` are wide Pandas tables: timestamps are rows and sensor series are columns.
`metadata` connects each series name to its device, channel, units, block, and slope.
Use long form for grouping and metadata filters. Use wide form for time plots and paired
values.
The examples below build on each other and keep the original tables unchanged.

### Select columns and dates, then sort or rename the view

```python
# Keep moisture series in P or Cc, using metadata rather than column-name guesses.
series_columns = metadata.index[
    metadata["block"].isin(["P", "Cc"])
    & metadata["channel"].str.startswith("soil_water")
].tolist()

# Pandas label slices include both endpoints. These dates use the table's local timezone.
table = daily.loc["2026-06-01":"2026-08-31", series_columns].copy()
table = table.sort_index()
display(table.head())

# Cosmetic names can change in a display view while canonical series keys stay intact.
display(table.rename(columns=lambda name: name.replace("::", " / ")).head())
```

`.loc[rows, columns]` selects both dimensions by label.
Pandas date slices include the end date, unlike the export's exclusive `stop`.
`.copy()` makes a working table before we add or change columns.
`.sort_index()` orders timestamps. `.rename(...)` here changes only the displayed copy.
Keep canonical series names when joining metadata or saving values for later analysis.

### Reshape to long form and join metadata

```python
# Turn the time index into a column, then unpivot each sensor column into rows.
long_table = table.rename_axis("time").reset_index().melt(
    id_vars="time", var_name="series", value_name="value",
)

# Each series should match one metadata row. The join checks that expectation.
long_table = long_table.merge(
    metadata.rename_axis("series").reset_index(),
    on="series", how="left", validate="many_to_one",
)
display(long_table.head(20))
```

`.reset_index()` moves the row index into a column.
`.melt(...)` retains `time` and creates `series` and `value` columns.
Missing values remain as rows with a missing `value`.
A left join keeps all value rows, including any with no matching metadata.
`validate="many_to_one"` raises an error if duplicate metadata keys would multiply rows.

### Group and summarize, then pivot back to wide form

```python
# Keep channels and units separate when summarizing sensor-day values.
block_summary = long_table.groupby(
    ["block", "channel", "unit"], dropna=False,
)["value"].agg(observed="count", median="median", lowest="min", highest="max")
display(block_summary)

# There is one value per time/series key in the existing daily summary.
wide_again = long_table.pivot(index="time", columns="series", values="value")
display(wide_again.head())
```

`.groupby(...)` forms groups and `.agg(...)` calculates named summaries.
`dropna=False` retains groups with missing labels. `count` excludes missing values.
Here `observed` counts retained sensor-day cells, not unique days or raw packets.
The median pools daily values from the selected probes within each group.
It is descriptive and does not make probes independent experimental replicates.

`.pivot(...)` uses unique time/series keys to recreate columns. It rejects duplicate keys.
`.pivot_table(..., aggfunc="median")` can instead aggregate repeated keys when that is
an explicit analytical choice. Do not use aggregation to conceal conflicting readings
or give repeated native tag copies extra weight.

### Derive changes, rolling views, and paired tables

```python
# Soil-water values use percent VWC, so changes are percentage points per daily row.
day_changes = table.diff()

# Average the past seven daily rows when at least five have values.
# Preserve missing cells at the plotted date so smoothing does not draw through gaps.
smoothed = table.rolling(window=7, min_periods=5).mean().where(table.notna())
display(day_changes.tail())
display(smoothed.tail())

# Compare only the first two selected series at times where both have values.
if len(series_columns) >= 2:
    paired_table = hourly.loc[:, series_columns[:2]].dropna()
    paired_table["difference"] = paired_table.iloc[:, 0] - paired_table.iloc[:, 1]
    display(paired_table.head())
```

`.diff()` subtracts the previous row and leaves a missing result if either value is missing.
It is not the six-hour regression slope used earlier.
`.rolling(...)` applies a moving window separately to each column.
This is a descriptive smoothing view. It does not replace `daily` or its cleaning rules.
`.iloc[:, 0]` selects a column by position rather than by its name.
The paired-table example chooses the first two series as an illustration.
Choose specific probes and inspect their metadata before interpreting the difference.

### Chart or save the derived view

```python
# Run section 5 first to define save_chart and its output directory.
if not table.empty:
    axis = table.plot(figsize=(12, 4), title="Selected moisture probes", ylabel="% VWC")
    axis.set_xlabel(analysis.TZ)
    save_chart("selected_moisture_example", axis.figure)

# Save a derived table beside this run's other results, retaining the time index.
long_table.to_csv(run_dir / "soil_water_long_example.csv", index=False)
```

`axis.figure` retrieves the figure containing the plotted axes.
The existing `save_chart` function displays and saves PNG/SVG copies in `chart_dir`.
The long table already has a `time` column, so `index=False` omits its row counter.
Rerunning these optional save commands replaces only those named derived files in this run.
They never use the source CSV as a save destination.
When a derived view informs a reported result, record its selection and extra cleaning rules
with the result. The original manifest does not automatically document these optional recipes.
""",
        ),
        (
            "markdown",
            r"""
## 14. Split matric potential and temperature into separate columns

The matric response stores two measurements in one text value. The first is matric
potential in kPa; the second is the temperature field. Split them into two named columns
so a temperature value never becomes part of the matric value.

These examples are optional. Copy each fenced block into a new code cell.
They create working tables and do not change the source CSV.

### Split ordinary two-field strings with Pandas

```python
import pandas as pd

# A small example works without reading the CSV or running preparation.
response_example = pd.DataFrame({
    "response": ["-9.9 16.6", "-10.7 17.", "-510.6 26", "0.0 14.0"],
})
# Split once on whitespace. expand=True produces two table columns.
fields = response_example["response"].str.split(n=1, expand=True)
fields = fields.reindex(columns=[0, 1])  # Keep two columns even for a one-field input.
split_example = response_example.copy()
# Convert each field separately; nonnumeric text becomes a missing value.
split_example["matric_kpa"] = pd.to_numeric(fields[0], errors="coerce")
split_example["temperature_field"] = pd.to_numeric(fields[1], errors="coerce")
display(split_example)
```

For `"-510.6 26"`, the result is `matric_kpa=-510.6` and `temperature_field=26`.
`[0]` selects the first split column and `[1]` selects the second.
`n=1` permits one split, and `expand=True` returns a table instead of a list in each cell.
The original response column remains beside the separated values.
`temperature_field` is the reported numeric field, not a unit conversion.
This direct string split is for ordinary pairs; use the parser below for framed responses.

### Separate fields from real cached records

Run the imports, configuration, and cached inventory section first in this kernel.
This reads at most 20 response rows from the selected native Parquet, without rescanning CSV.
Change `device` to the matric logger we want.

```python
# Pick one logger; SDI-12-LS-US915-5 is F upslope.
device = "SDI-12-LS-US915-5"
response_preview = analysis.to_pandas(
    dataset.raw.filter(
        (pl.col("device_name") == device)
        & pl.col("measurement").is_in([analysis.RAW, analysis.DIRECT])
    ).select("timestamp", "device_name", "measurement", "value"),
    limit=20,
)
```

`pl.col(...)` names a column in a lazy query. `&` combines the device and measurement
conditions. `.is_in(...)` accepts either response alias, and `.select(...)` chooses columns.
`limit=20` bounds the Pandas preview. Native aliases can produce repeated observations in
this preview; the prepared analysis tables already handle those aliases.

```python
from sensors.influxdb.matric_response import decode_response

# The shared parser handles ordinary pairs, signed SDI responses, and supported frames.
readings = response_preview["value"].map(decode_response)
split_responses = response_preview.copy()
split_responses["matric_kpa"] = readings.map(
    lambda reading: reading.potential_kpa if reading is not None else float("nan")
)
split_responses["temperature_field"] = readings.map(
    lambda reading: reading.temperature_raw if reading is not None else float("nan")
)
display(split_responses.head(20))

# Select matric alone. Only a missing matric value removes a row here.
matric_only = split_responses.loc[:, ["timestamp", "device_name", "matric_kpa"]].dropna(
    subset=["matric_kpa"]
)
display(matric_only.head(20))
```

`.map(...)` applies a function to each response. The parser returns a reading with separate
fields, or `None` if it cannot parse the response. The `lambda` expressions select each field.
`.loc[:, columns]` keeps all rows and only the listed columns.
`dropna(subset=["matric_kpa"])` checks matric alone; it does not require a temperature.
The separated values are parsed source fields. For the notebook's accepted, deduplicated
hourly matric series, use the existing analysis table rather than aggregating this preview.


### Select separate columns from the prepared hourly table

Run the aggregation section first. The response has already been split and decoded there.
Use the matric channel directly, keeping the second field in its own column if needed.

```python
# Inspect logger locations to choose the device, rather than guessing from its number.
display(metadata.loc[metadata.channel.eq("matric_potential_kpa")])

device = "SDI-12-LS-US915-5"
separate_hourly = hourly.loc[:, [
    device + "::matric_potential_kpa",
    device + "::temperature_second_field_raw",
]].rename(columns={
    device + "::matric_potential_kpa": "matric_kpa",
    device + "::temperature_second_field_raw": "temperature_field",
}).copy()
display(separate_hourly.head(20))

# Keep only matric for downstream comparisons. Temperature availability has no effect.
matric_hourly = separate_hourly.loc[:, ["matric_kpa"]].dropna(subset=["matric_kpa"])
display(matric_hourly.tail(20))
```

`device + "::channel"` constructs the existing series name.
`.rename(columns={old: new})` supplies shorter headings on the new table.
The time index stays attached, so both columns remain aligned by hour.
The raw second field receives no unit conversion. The matric column keeps the existing
accepted-value policy. To select daily matric values, use `daily` in place of `hourly`
and select only `device + "::matric_potential_kpa"`.
""",
        ),
    ]
