# Sensor data analysis

Read, check, decode, compare, and chart a local IHV sensor CSV. Run cells in order. After a
kernel restart, run the earlier code cells again before continuing. Saved tables and execution
numbers do not restore Python variables in the new kernel. The default range covers January
through August 2026. Source CSV files stay unchanged. This notebook performs descriptive
analysis. It does not create forecast targets or fit models.

Install missing packages in this kernel: `%pip install pandas numpy matplotlib 'polars>=2,<3'`.
The shared helpers live in `sensors/influxdb/sensor_csv_analysis.py`. The matric response
parser lives in `sensors/influxdb/matric_response.py`. Run in the Sensor Data JupyterHub
profile or from an IHV checkout. No database access or private credentials are needed.

The workflow uses a streaming CSV scan, a filtered Parquet copy, and decoded working records.
Only previews and hourly aggregates enter Pandas. Full-file channel counts expose unexpected
omissions.

## Tools used in this notebook

JupyterLab is the editor and output viewer. The Python kernel runs the code and holds variables
in memory. Saved files survive a kernel restart, but those variables do not. The libraries
below run inside that kernel unless the cache starts its background worker.

| Tool                                | Role here                                                           |
| ----------------------------------- | ------------------------------------------------------------------- |
| Polars (`pl`)                       | Query large datasets with lazy expressions and streaming execution. |
| Pandas (`pd`)                       | Handle previews, timestamp indexes, and smaller summary tables.     |
| NumPy (`np`)                        | Perform array operations and place evenly spaced chart labels.      |
| Matplotlib (`plt`)                  | Create figures, axes, lines, coverage images, and PNG/SVG files.    |
| IPython display tools               | Render tables and saved chart images in notebook output.            |
| Python standard library             | Manage paths, timezones, settings, run names, and JSON receipts.    |
| Shared analysis helper (`analysis`) | Decode, check, aggregate, compare, and plot sensors.                |
| Persistent cache (`AnalysisCache`)  | Save, restore, or resume preparation stages.                        |
| Matric response parser              | Parse response fields and framing inside the shared decoder.        |

**Why use both Polars and Pandas?** The raw export can be larger than available memory. Polars
builds lazy queries so selection and grouping can happen before results are collected.
Streaming execution processes data in batches where supported. Pandas provides convenient tools
once results are small enough to work with in memory. The notebook uses Pandas for previews,
hourly/daily summaries, and comparison tables. It does not load the whole raw CSV into a Pandas
DataFrame.

**How the tools connect.** The cache converts the CSV to native Parquet once. Polars selects
and decodes records through the shared helpers, with daily checkpoints. The cache saves
hourly/daily summaries for Pandas, and Matplotlib charts those summaries. IPython displays the
results. Changing plot choices does not require another raw CSV scan.

**Files and formats.** CSV is the original text export. Parquet is the compressed, column-based
working format used for repeated queries. JSON records settings and completion receipts. PNG
stores raster chart images, while SVG preserves vector geometry. These are file formats, not
additional Python libraries. The source CSV stays unchanged. Query speed and cache reuse do not
establish sensor accuracy or prove that an export contains every physical sample.

**Reading the code.** `#` starts a comment. Python ignores the rest of that line. `=` assigns a
value, while `==` compares values. Indented lines belong to the preceding `if`, `for`, or `def`
block. Parentheses let a command span several lines. `object.method(...)` calls a function
attached to an object. Named arguments such as `limit=12` state which setting receives a value.

**Installation command.** `%pip` installs into the current notebook kernel's environment. Run
the command in a code cell only if packages are missing. The quoted requirement
`'polars>=2,<3'` permits Polars 2 releases and excludes Polars 3.

**Imports and paths.** `import pandas as pd` gives a module a short alias. `Path(...)`
represents a filesystem path, and `/` joins path components. `next(generator, None)` returns
the first matching helper folder or `None`. The generator checks candidates in order without
building another list. `*Path.cwd().parents` expands the parent directories into that search
tuple. `sys.path.insert(0, ...)` makes the chosen helper folder the first import search
location. The `# noqa: E402` comments tell Ruff that these imports intentionally follow path
setup.

Native tag copies and response aliases cannot give an observation extra weight. Conflicting
exact-time values have no accepted value. Missing hours stay missing.

## 1a. Find a saved CSV

In JupyterHub, exports are saved under `/home/jovyan/sensor-exports` (`~/sensor-exports`). Run
the next cell to list CSV files there. This only lists files. It does not read the data or
choose a file. Copy the **relative filename** from its output into `CSV_FILE` in section 1b. If
the list is empty, use the export notebook to save a CSV first.

`EXPORT_DIR` controls which folder is searched. `IHV_SENSOR_EXPORT_DIR` can override that
folder for automated runs. The helper code under `/opt/ihv` is separate from the CSV files in
your persistent Hub volume.

**Syntax in the next cell.** `os.environ.get(name, default)` reads an environment variable or
uses the default. `.expanduser()` expands `~`, and `.resolve()` produces an absolute path.
`rglob("*.csv")` searches this folder and its subfolders for matching filenames. `sorted(...)`
puts the results in a stable order. `any(...)` detects a hidden path component.
`f"...{expression}..."` inserts a calculated value into a string. The `:,` format in
`{path.stat().st_size:,}` adds thousands separators to the byte count. The expected output is a
file list, not a data preview.

## 1b. Choose the CSV and configure the read

Edit the **first line** of the next cell. Keep the filename inside quotes, then run the cell.
For a file from the list above, use its path relative to `EXPORT_DIR`:

```python
CSV_FILE = "your-export-folder/sensor-data.csv"
```

You can also use a full path, for example:

```python
CSV_FILE = "/home/jovyan/sensor-exports/your-export-folder/sensor-data.csv"
```

Replace `your-export-folder` with an actual folder from the list. A relative filename is
resolved inside `EXPORT_DIR`, regardless of the notebook's working directory. `CSV_PATH` below
shows the resolved path. For automated runs, `IHV_SENSOR_CSV` supplies the filename when
`CSV_FILE` is empty. An explicit `CSV_FILE` takes priority. Hub requires an explicit choice.
When running locally with both settings empty, the default is the repository's
`ihv-sensor-data-2026.csv`.

A filename or file size alone does not establish completeness. Check the inventory and coverage
after choosing a CSV.

Set the source path, dates, and optional filters. Start is inclusive. Stop is exclusive. Dates
need explicit UTC offsets. Empty filter tuples include all values. Block, device, and
measurement filters combine with AND. Use `analysis_channels_only=False` to retain other raw
channels. Their units are not guessed by the decoder.

The default destination is `~/ece514` in JupyterHub and `~/Downloads/ece514` locally. Charts go
in its `charts` directory. Each chart run creates new directories. Preparation uses a
persistent cache under `OUTPUT_ROOT/sensor-analysis-cache`, shared across kernel restarts and
chart runs. The first preparation converts the CSV in one streaming pass. Inventory,
selections, daily decoding, and hourly/daily summaries then use Parquet and saved tables.
Completed stages have receipts; unfinished attempts are not reused. Decoding resumes at the
first unfinished UTC day. Exact-time duplicates, aliases, and faults stay together.

`HASH_SOURCE=False` avoids a separate full-file checksum read. Set it to `True` when you need a
SHA-256; that hash is also cached. Cache identity checks resolved source path, size,
modification/change times, inode, settings, and relevant code versions. Edits that preserve all
those source attributes cannot be detected without reading the bytes. A new export or changed
settings automatically selects the appropriate cache. Changing chart blocks or the matric
reference does not repeat preparation.

With `BACKGROUND_PREPROCESS=True`, cell 8 follows a detached worker's saved log. Interrupting
its wait or restarting the kernel leaves the worker running while the Hub server is running.
Rerun cells 2, 4, 6, and 8 to reconnect. If the Hub server stops, the worker stops too, and
completed stages are reused on the next run. Large first-time exports can still take minutes.
Progress reports completed decode batches and a heartbeat every 15 seconds during longer
stages. `[*]` means a cell is running or queued. A numbered prompt means its execution ended.
Check for a completion message or an error before continuing.

**Configuration syntax.** `CSV_FILE.strip()` removes spaces at the ends of the filename.
`a or b` uses `b` when `a` is empty here. `True` and `False` are Boolean settings. A tuple
groups values: `blocks=()` includes all blocks, while `blocks=("P",)` selects P. The comma is
required for a tuple with one item. `None` means no value has been supplied. `start=` and
`stop=` are named arguments to `CsvSelection`. The offsets `-08:00` and `-07:00` account for
Pacific standard and daylight time.

`strftime("%Y%m%dT%H%M%SZ")` formats UTC year, month, day, hour, minute, and second.
`uuid4().hex[:8]` takes the first eight characters of a random identifier.
`mkdir(parents=True, exist_ok=False)` creates missing parents and rejects an existing run
folder. `lambda message: ...` is a small callback that the cache calls with progress text.
`flush=True` sends that text to notebook output immediately. The expected output lists the
chosen CSV, persistent cache, and new result folders.

## 2. Inventory and preserve selected raw records

This step inventories every source channel and writes selected native rows to a working file.
The table counts observations, not independent sensor events. Examine measurement names and
dates before interpreting gaps. Counts alone cannot prove that the source export contains every
physical sample.

This cell prepares the inventory, selection, decoded days, and summary cache. The first CSV
conversion needs one full scan. Later stages and reruns use that cache. It prints ongoing
status and tables when preparation finishes. If an earlier cell still shows `[*]`, this cell
can be queued with no output yet. Rerunning this cell reconnects to a running preparation or
validates completed caches. Saved receipts allow reuse in a new kernel. An existing file
without a valid receipt is never treated as a completed stage. Older unregistered working files
remain intact.

**Commands and result.** `globals()` contains variables defined in this kernel. The opening
guard raises an error if required setup is missing. `cache.prepare(...)` builds missing stages
or validates saved completion receipts. `cache.read(selection)` then opens selected native
records and inventory tables. `dataset.raw` is a Polars lazy query. It describes work without
loading the full table. `.select(...)` chooses columns. `analysis.to_pandas(..., limit=12)`
collects a small preview. `display(...)` renders a table. `.head(80)` limits displayed
inventory rows. `pd.Series(...)` presents the receipt as a labelled, one-dimensional table.
Expect progress messages, a completion receipt, channel counts, and 12 sample rows.

## 3. Decode and inspect quality

Run cells 2, 4, 6, and 8 first in the current kernel. After a kernel restart, select this code
cell and use **Run > Run All Above Cells**, wait for cell 8's completion message, then run this
cell. This restores setup and reuses completed stages on disk. Saved inventory tables alone do
not restore Python variables.

Soil channels retain separate probe numbers, units, and terrain positions. A zero soil status
flag, known numeric fault code, or invalid VWC value has no accepted value. Missing status
flags are not proof of health. The ATMOS decoder uses the repository's weather contract.
Interval rainfall reports are summed after deduplication.

A matric response has two fields: reported potential and temperature. Recorded potential zeros
remain zero. They do not prove saturation. Recognized framing trailers are checked when
checksum bytes are available. Missing checksum bytes remain flagged. Parsing does not establish
physical accuracy or calibration.

Early Cc potential is shown as reported kPa, with an explicit assumption flag. Its early
temperature field is Fahrenheit-like until March 21, 07:52 PDT. Converted values are estimates
with unconfirmed units. Later integer prefixes lack fractional digits. One-digit prefixes are
not reconstructed. Complete temperature values, estimates, and raw second fields remain
separate channels. Cc's block chart shows potential and independent soil temperature. It omits
matric temperature.

**Commands and syntax.** `observations, decoded_paths = ...` unpacks two returned values. The
observations remain lazy, and the paths identify saved daily Parquet files.
`.group_by(...).agg(...)` combines rows with the same device, channel, and quality flags.
`pl.len()` counts all rows in a group. `pl.col("accepted_value").count()` counts non-null
values. `.alias(...)` names the resulting column. `!=` means unequal, so the last filter
selects rows outside the ordinary numeric quality category. `limit=None` collects the whole
grouped quality table, whose rows represent groups rather than raw samples. `.sort_values(...)`
orders the Pandas result for inspection. Expect counts by quality category and a bounded sample
of flagged records.

## 4. Aggregate and measure coverage

UTC clock-hour bins contain medians of accepted observations. Rainfall uses sums of unique
interval reports. Local daily values contain medians of those hourly values and require 18
observed hours by default. This gives each observed hour equal weight. It does not fill gaps or
carry values forward. Pacific local days can have 23 or 25 hours during daylight-saving
changes. These are descriptive clock-hour bins, separate from a forecast protocol's
trailing-hour inputs.

**Table syntax.** A DataFrame is a table with labelled rows and columns. These summary tables
use timestamps as row indexes and sensor series as columns. The four names on the left of
`cache.aggregate(...)` unpack hourly values, daily values, daily observed-hour counts, and
series metadata. `.count()` counts nonmissing values per column. `.isna()` marks missing
values, and `.sum()` counts those marks. `.min()` and `.max()` report observed ranges.
`metadata.join(...)` matches series names in the indexes, rather than matching row positions.
`ascending=False` orders gaps from longest to shortest. Expect a coverage table and the 30
longest gaps.

## 5. Create charts and save copies

Use the shared plotting functions to build more figures from explicit columns. Every figure is
displayed and saved as PNG and SVG. Ca remains a separate block. The user reports Goldridge
soil, factory calibration, matric probes at about 18 inches, and quad probes at the same depth
with about one metre of horizontal spacing. Separate locations can reflect real soil
differences. Paired differences alone cannot identify calibration bias.

**Chart commands.** `def save_chart(name, figure):` defines a function for repeated use. A
dictionary such as `figures[name] = {...}` stores file paths under a chart name.
`savefig(..., dpi=160)` saves a PNG at 160 dots per inch. The SVG copy keeps vector geometry.
`Image(filename=...)` displays the saved PNG. `plt.close(...)` releases the figure afterward.
The `for` loop calls this function for each selected block with available series.

**Coverage image syntax.** `.eq(...)` tests equality for each series. `|` combines masks with
OR, and `metadata.index[mask]` selects matching series names. `.tolist()` turns that index into
a Python list. `.T` transposes the day-by-series table. `imshow(...)` maps each observed-hour
count to a color, using a fixed 0-to-25 range. `aspect="auto"` fits the image to the axes.
`interpolation="nearest"` avoids smoothing the cells. `np.linspace(...)` selects evenly spaced
tick positions, and `.astype(int)` makes integer indexes. The color bar shows observed hours,
rather than moisture or matric potential.

## 6. Compare probes within blocks

Pairs use simultaneous observed hours. A positive A-minus-B difference means A reads higher.
Median differences and their spread describe disagreement. They do not distinguish instrument
bias from placement, soil contact, or soil variation. Start with quad probes on one device.
Change the column selection to compare terrain positions within a block.

**Selection and table commands.** `&` combines Boolean masks with AND. Here a series must
belong to the chosen block and start with `soil_water`. `len(columns) >= 2` requires at least
two probes for a comparison. `.append(table)` adds a result to a list, and `pd.concat(...)`
combines those results. `ignore_index=True` gives the combined table a new sequential row
index. The expression `result if condition else fallback` chooses an empty table when no pairs
exist. `replace(" ", "_")` makes chart filenames easier to use in commands. Expect one probe
chart per eligible block and a table of paired disagreements.

## 7. Check temperature interpretations

Compare each raw matric second field as Celsius and as Fahrenheit with independent soil
temperatures in the same block. This is a diagnostic comparison, not a unit correction rule.
The full-season medians can conceal a change. Adjust the date slice to inspect each suspected
phase. Do not infer units from a single comparison or merge prefix estimates into complete
values.

**Temperature syntax.** `.loc[column, "block"]` reads metadata by row and column label.
`.median(axis=1)` takes a median across soil probes for each hourly row. The Fahrenheit
candidate uses `(F - 32) * 5 / 9`. It tests an interpretation without changing raw data.
`candidates[[candidate, "soil_reference_C"]]` selects two columns. `.dropna()` keeps only
paired hours with both values present. `.abs().median()` gives the median absolute disagreement
in Celsius. `.resample("D")` groups timestamps by calendar day in the index's timezone.
`.where(counts >= MINIMUM_DAILY_HOURS)` leaves insufficiently observed days missing. Expect
comparison scores and a Cc chart of the competing temperature interpretations.

## 8. Inspect raw excursions

Daily medians hide short spikes. This example opens Cc's March excursion at source resolution.
Edit the block and dates to inspect any other interval. `number` retains parsed values.
`accepted_value` excludes conflicting keys. Keep quality and raw response fields beside the
plot. A rapid spike is evidence of an abnormal reading. It does not locate the hardware fault.

**Interval filter syntax.** `pl.col(...)` refers to a Polars column expression. Each comparison
is in parentheses before `&` joins the conditions. `>= zoom_start` includes the start, and
`< zoom_stop` excludes the end. `.sort("time")` orders records before collection. This short
interval uses `limit=None`. `.to_pydatetime()` passes a timezone-aware Python datetime to the
filter. `pd.to_datetime(..., utc=True).dt.tz_convert(...)` displays the same instants in local
time. `.nsmallest(12, "number")` shows the 12 most negative parsed readings.
`linestyle="None", marker="."` plots separate dots, without lines across missing records.
Expect the extreme raw responses and a plot at the original sampling resolution.

## 9. Compare thresholds and drying trends

Threshold summaries count observed hourly medians at or below each reference value. Missing
hours are outside the denominator. A zero plateau remains recorded data. The selected reference
is -500 kPa. These counts do not establish an optimal irrigation trigger. A six-hour slope uses
past bins and elapsed time. The 24-hour projection extends that slope. It is a descriptive
baseline calculation. Future outcomes and model scores are not computed here.

**Trend and plot commands.** `pd.DataFrame(index=hourly.index)` starts a table on the same time
grid. Assigning `trends[new_name] = ...` adds a column aligned to that grid. The projection
uses `current_kPa + 24 * slope_kPa_per_hour`. Multiplying hours by kPa/hour yields a change in
kPa. It assumes that the past slope continues. `figure.axes[0]` selects the first plot axis.
`.axhline(...)` draws a horizontal reference. `ls="--"` gives the line a dashed style.
`.dropna(how="all")` removes rows where every trend is missing, and `.tail(12)` previews the
end. Expect threshold counts, a cross-block matric chart, and recent slope/projection values.

## 10. Compare wetting with weather

Use aligned hourly matric potential and ATMOS rainfall. A rise toward zero can follow wetting,
but zero values do not prove saturation. Missing rainfall is not treated as zero rainfall. This
chart shows timing. It does not establish that rainfall caused a change.

**Figure syntax.** `plt.subplots(2, 1)` creates two rows and one column of axes. `fig`
represents the whole figure, while `axes[0]` and `axes[1]` represent its panels. `sharex=True`
aligns their time axes. `layout="constrained"` makes room for titles and labels.
`ax.plot(x, y, label=...)` adds one series. `.legend(...)` displays its label.
`.grid(alpha=0.2)` adds a grid with low opacity. The opening `if` skips the figure when either
required channel group is absent. Expect matric potential above rainfall, with separate units
and a shared timeline.

## 11. Export analysis tables and provenance

Save derived tables and a receipt with source identity, selection, quality policy, and chart
paths. The selected and decoded Parquet files support further filtering without another CSV
scan. For example, use `observations.filter(...)` and `analysis.to_pandas(...)`. Set a small
preview limit. Collect a full interval only when it fits available memory. Raw native tags
remain in the working Parquet file named in `dataset.receipt["working_file"]`. Decode quality
remains in the daily Parquet files listed in `decoded_paths`.

**Save commands and receipt syntax.** `{name: frame, ...}` maps output names to tables.
`.items()` yields each name/table pair for the loop. `.to_csv(..., index=True)` includes row
labels, such as timestamps, in each derived CSV. Existing derived files in this run folder can
be replaced when this cell is rerun. The source CSV is not a save destination. `stat().st_size`
and `stat().st_mtime_ns` supply size and modification time for the final check. That metadata
check does not compare every source byte. Enable `HASH_SOURCE` for a recorded input checksum.

`asdict(selection)` turns the settings dataclass into a dictionary.
`[str(path) for path in decoded_paths]` builds a JSON-ready list of filenames. The dictionary
comprehension under `helper_sha256` records a hash for each listed helper file.
`json.dumps(..., indent=2)` formats the receipt as readable JSON text. `.write_text(...)` saves
it, and `"\n"` adds a final newline. Expect derived CSV tables and `manifest.json`, plus the
number of saved chart pairs.
