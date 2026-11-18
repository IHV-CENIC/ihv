"""CSV analysis setup and inventory cells."""


def cells() -> list[tuple[str, str]]:
    """Return ordered csv analysis setup and inventory cells."""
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
from common.io.file_hashes import sha256_file  # noqa: E402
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
    ]
