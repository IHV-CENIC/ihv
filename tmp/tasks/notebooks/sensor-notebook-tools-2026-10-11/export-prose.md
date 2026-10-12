# Export public IHV sensor data

Use the Sensor Data profile in JupyterHub, or open this notebook from an IHV checkout. The Hub
refreshes `sensor-data-export.ipynb` on every launch. Save custom edits under another filename
if you want to keep them. Previously exported files are retained. The Hub image includes
Python, `influxdb-client`, `pandas`, and `openpyxl`. For a local checkout, install missing
packages in your notebook kernel with `%pip install influxdb-client pandas openpyxl`.

JupyterHub requires your usual sign-in. No private database credentials are needed. The shared
module uses the included public read-only credential. It does not read the repository `.env` or
private token overrides.

1. Inspect the available sensor types and blocks.
2. Set a UTC date range and optional filters.
3. Choose CSV, JSON, or Excel, then export.

## Tools used in this notebook

JupyterLab is the editor and output viewer. The Python kernel runs the code and holds variables
such as `filters` and `result` in memory. Saved exports survive a kernel restart, but those
variables do not.

| Tool                    | Role here                                                               |
| ----------------------- | ----------------------------------------------------------------------- |
| InfluxDB                | Store sensor observations queried through the public read-only route.   |
| `influxdb-client`       | Send database queries and read native response records.                 |
| Flux                    | Express the query built by the helper from `ExportFilters`.             |
| Pandas (`pd`)           | Hold batches and previews, then group values for measurement discovery. |
| openpyxl                | Write Excel workbooks using write-only mode inside the exporter.        |
| IPython display tools   | Show tables and update one Markdown progress message in place.          |
| Python standard library | Handle UTC dates, paths, settings, CSV/JSON, and temporary files.       |
| Shared export helper    | Filter, fetch batches, retain native values, and publish files.         |
| Checked-in fleet map    | Supply current device metadata for the catalog and filters.             |

**How the tools connect.** The catalog supplies device names and current metadata.
`ExportFilters` stores your selection. The shared helper builds Flux queries, and
`influxdb-client` retrieves observations from InfluxDB in bounded date windows. The exporter
writes each returned batch to the requested files and retains a small preview. IPython shows
progress and the final paths. This notebook exports raw records for later analysis. It does not
decode matric responses, apply sensor quality exclusions, or create charts.

**Memory and file writing.** `export_sensor_selection(...)` writes batches as they arrive, so
the full selection need not fit in memory. `load_sensor_export(...)` instead combines its
selection in memory. The discovery cell uses that function with a seven-day cap. CSV and JSON
use Python's built-in writers. Excel uses openpyxl and splits large selections across
workbooks. The helper publishes the files only after all batches and formats succeed.

**Files and access.** CSV, JSON, and XLSX are output formats, not three separate data sources.
The public read-only credential permits queries and cannot write observations to InfluxDB. The
notebook writes export files to your filesystem. Fleet labels describe current metadata, while
timestamps identify when observations were recorded. An exported value remains a reported
sensor value, not a verified physical measurement.

**Reading the code.** `#` starts a comment, and `=` assigns a value to a variable.
`object.method(...)` calls a function attached to an object. Parentheses let one command span
several lines. Indented lines belong to the preceding `if`, `for`, or `def` block. Run the
cells from top to bottom after a kernel restart. Saved output does not restore variables in a
new kernel.

**Installation command.** `%pip install influxdb-client pandas openpyxl` installs packages into
the current notebook kernel's environment. Run it in a code cell only if packages are missing.
`influxdb-client` reads InfluxDB, `pandas` handles tables, and `openpyxl` writes Excel files.

**Setup syntax.** `from module import name` imports selected tools. `Path.cwd()` means the
current working folder, and `Path(...) / "folder"` joins paths. `os.environ.get(name, default)`
reads a setting or uses its default. The `*` in `*Path.cwd().parents` expands parent folders
into the candidate tuple. `next(...)` chooses the first matching helper folder. If none
matches, it raises `StopIteration`. Use the Sensor Data profile or open the notebook inside an
IHV checkout. `sys.path.insert(0, ...)` makes that folder the first import search location.
`# noqa: E402` tells Ruff that these imports intentionally follow path setup.

`catalog = sensor_catalog()` reads the checked-in fleet map, not observation data.
`display(catalog)` shows the device and metadata table to use for your filters.

## Select observations

Edit the `ExportFilters(...)` values in the next code cell, then run that cell. The default
selection covers the last 24 hours for all devices in the catalog.

### Date range

`start` is inclusive and `stop` is exclusive. The start must be earlier than the stop. Use full
ISO timestamps with `Z` for UTC or an explicit UTC offset. For one UTC calendar day, use
`start="2026-09-14T00:00:00Z"` and `stop="2026-09-15T00:00:00Z"`. Midnight on September 15 is
excluded. `"2026-09-14T08:00:00-07:00"` is equivalent to `"2026-09-14T15:00:00Z"`. For the last
seven days, change `timedelta(days=1)` to `timedelta(days=7)`. Use a short range first to check
your selection before requesting a larger export.

### Optional filters

| Filter                 | Selects                                                | Example                           |
| ---------------------- | ------------------------------------------------------ | --------------------------------- |
| `sensor_types`         | Catalog `sensor_type`                                  | `("EM500-CO2-915M",)`             |
| `blocks`               | Current block labels from the catalog's `block` column | `("P", "Cc")`                     |
| `device_names`         | Catalog `device_name`                                  | `("EM500-CO2-915M-1",)`           |
| `measurements`         | Canonical measurement names                            | `("device_frmpayload_data_co2",)` |
| `slopes`               | Catalog `slope`                                        | `("upslope", "downslope")`        |
| `labels`               | Catalog `label`                                        | `("CO₂ Sensor - P",)`             |
| `latitude_range`       | Latitude in decimal degrees                            | `(38.45, 38.47)`                  |
| `longitude_range`      | Longitude in decimal degrees                           | `(-122.91, -122.88)`              |
| `altitude_asl_m_range` | Altitude in meters above sea level                     | `(30, 60)`                        |

Numeric ranges include both endpoints. Use `(minimum, maximum)` or `None` for no restriction.
Devices with missing metadata do not match an active filter on that field. All metadata comes
from the current fleet map. A slope is a category, not an angle. Latitude and longitude ranges
together select a rectangular area. For western longitudes, the more negative number comes
first.

Use Python tuples of quoted names for category filters. `()` applies no category restriction.
Keep the trailing comma for one value: `("P",)`. `("P")` is a string, not a tuple. For multiple
values, use `("P", "Cc")`. Names must match exactly, including capitalization. Wildcards,
partial names, regular expressions, and comparisons such as `">400"` are not supported.

Values within one filter combine with OR. Different filters combine with AND. For example,
these settings select CO2 observations from EM500 devices in either P or Cc:

```python
sensor_types = (("EM500-CO2-915M",),)
blocks = (("P", "Cc"),)
device_names = ((),)
measurements = (("device_frmpayload_data_co2",),)
```

Copy those settings into `ExportFilters(...)`, keeping the `start` and `stop` arguments. To
select one device, set `device_names=("EM500-CO2-915M-1",)` and clear the other
device-selection filters. Otherwise, that device must match all selected metadata filters. To
select CO2 and temperature together, use:

```python
measurements = (("device_frmpayload_data_co2", "device_frmpayload_data_temperature"),)
```

Measurement names depend on the sensor family. The catalog lists devices, types, and blocks,
but not measurements. To find measurement names, run the measurement discovery cell below. Copy
the exact names into your filter.

If you get `No fleet devices match the export filters`, check your names and combined
selections against the catalog. Zero observations means the selected devices have no matching
observations in that interval. Check the measurement names or try another date range, then
rerun the selection and export cells.

Block labels come from the current checked-in fleet map. They do not prove a device's location
at the observation time. Sensor types use fleet application names, with the SE01 family grouped
as `SE01-LS`. Canonical measurement names and raw values remain unchanged.

**Date commands.** `datetime.now(timezone.utc)` captures a timezone-aware UTC endpoint.
`timedelta(days=1)` represents a duration of 24 hours. Subtracting it from `stop` gives the
default start. `.isoformat()` converts each endpoint into timestamp text with its UTC offset.
To use fixed dates, replace the expressions assigned to `start=` and `stop=` with quoted
timestamp strings. The variable `stop` is a datetime, while `filters.stop` is the formatted
string in the settings.

**Filter syntax.** `ExportFilters(...)` creates a settings object using named arguments. `()`
is an empty tuple, and `None` means no numeric range is supplied. A category tuple such as
`("P", "Cc")` contains alternative names. A numeric tuple such as `(30, 60)` supplies an
inclusive interval rather than two alternatives. `f"...{filters.start}..."` inserts the actual
setting into the printed selection message. This cell only defines settings and prints the
interval. It does not query or save data.

## Save the exports

Long date ranges are fetched in daily batches and written to disk as they arrive. The progress
display says `Exporting` while work continues and shows completed/total batches. Its percentage
measures the selected date range already exported, not a known fraction of rows. Batches count
planned daily windows. Timeout retries can split a window into smaller queries. The planned
total stays fixed, and a window completes only after all its pieces are written. The
observation total is estimated from the record rate in the time range exported so far. The `~`
marks an estimate. Gaps and changing reporting rates can make this estimate change. The
estimate appears after the first nonempty interval. No separate full-range count is needed.
`Finalizing files` means writing continues. Only `Export complete` confirms published files.
Wait for the final file paths.

Batching settings come from the selected `start` and `stop`, not `export_formats`. Each query
covers at most 24 hours. The last batch can be shorter. Each query has a two-minute timeout.
Timed-out windows split in half automatically. Windows of one hour or less are not split
further. A remaining query failure stops the export. These limits are set by the shared
exporter. `status` only controls the progress display. A failed export does not publish partial
files. You can rerun the export cell to try again. The preview shows only the first 20
observations; all matching observations are exported.

Each row contains a UTC timestamp, device name, sensor type, current block, measurement name,
and value. It also includes `slope`, `latitude`, `longitude`, `label`, and `altitude_asl_m`.
Coordinates are latitude and longitude in decimal degrees. Altitude is in meters above sea
level. These fields describe the current fleet map, not historical positions. Missing metadata
stays empty. The export also includes `value_type` and `source_tags_json`. `value_type` is the
database's native type, such as `double`, `long`, or `string`. `source_tags_json` retains the
original series tags, including the device and application names. These tags can distinguish
source records that share a timestamp, measurement, and value. The export keeps those records
separate. It does not remove sensor sentinels or decode raw responses. UTC timestamps retain
nanosecond precision when the database supplies it. Timestamp text retains its UTC offset in
all formats. An empty result still exports column headers to CSV and Excel, and an empty list
to JSON.

Historical readings hidden by database field metadata became queryable after the October 4,
2026 repair. New exports include the recovered readings. Saved exports do not refresh
automatically.

The Hub saves files under `~/sensor-exports`. A local checkout uses `tmp/sensor-exports`. Each
run uses a new directory. Existing files are never replaced.

Set `export_formats` in the next cell to choose the files to generate:

- `("csv",)` generates CSV only (the default).
- `("xlsx",)` generates Excel only.
- `("csv", "xlsx")` generates CSV and Excel.
- `("csv", "json", "xlsx")` generates all three formats.

Keep the comma when choosing a single format. Each printed path is one generated file. Existing
exports from earlier runs remain in their original directories.

Each Excel workbook holds at most 1,048,575 observations plus its header. Larger Excel exports
split into `sensor-data-part-001.xlsx`, `sensor-data-part-002.xlsx`, and so on. Every part
repeats the column headers and preserves observation order. Smaller Excel exports use
`sensor-data.xlsx`. CSV and JSON each remain a single file.

**Output path commands.** `strftime("%Y%m%dT%H%M%S%fZ")` formats a UTC timestamp for a folder
name. The fields represent year, month, day, hour, minute, second, and microsecond. The `T` and
`Z` are literal characters. `output_root / export_name` joins path components.
`IHV_SENSOR_EXPORT_DIR` selects the root when the environment variable is set. The Hub sets it
to `/home/jovyan/sensor-exports`. To override it in this kernel, set an absolute path before
running the save cell:

```python
os.environ["IHV_SENSOR_EXPORT_DIR"] = "/home/jovyan/sensor-exports"
```

`Path(...)` here does not expand a literal `~`. Use the full path for an override. The exporter
creates the new run directory. It rejects an existing directory with the same name.

**Progress callback syntax.** `display(..., display_id=True)` returns a handle for one output
area. `def show_export_progress(state):` defines a function that receives the export's current
state. `.update(Markdown(state.message()))` replaces the text in that area.
`status=show_export_progress` passes the function itself. Adding `()` would call it
immediately. The exporter calls the function during the export, including finalization and
completion. The daily window and timeout limits are set in the helper, not arguments in this
cell. The row count so far is exact. The projected full-range total is approximate until
finalization.

**Export and result commands.** `result = None` clears the previous result reference.
`export_sensor_selection(...)` fetches records and writes the selected file formats. This call
runs in the notebook kernel. Keep the server running until it completes. It has no disk
checkpoint resume like the analysis cache. A rerun starts a new export in a new folder.
`display(result.preview)` shows at most the first 20 rows after completion.
`for destination in result.paths:` prints each completed file path. The expected result is a
completion message, a preview table, and the saved paths.

## Try another selection

To export only CO2 observations from block P, set `blocks=("P",)` and
`measurements=("device_frmpayload_data_co2",)`. Run the selection and export cells again. If no
devices match, check the catalog. If no observations match, try a recent date range.

### List a sensor type's measurements and dtypes

Change `sensor_type` below to an exact value from the catalog's `sensor_type` column. The cell
lists the combined measurements observed across all devices of that sensor type within at most
the last seven days of your selected `start` and `stop`. It ignores the other selection
filters. Expand the date range to find measurements that devices report less often. An empty
table means no observations matched.

`devices_reporting` counts devices with an observation for that measurement in the interval.
Measurement coverage can differ within a catalog sensor type and date range. For EM500-CO2
devices, battery reports have a separate schedule: on network join and about once per day.
Routine sensor packets need not contain a battery field. See the [Milesight uplink
reference][em500-uplink].

[em500-uplink]:
  https://www.milesight.com/products/docs/en/em500-co2/protocol/em500/em500-co2-uplink.html

Use a range of several days to discover infrequently reported measurements. A missing
measurement does not by itself prove a sensor or ingestion fault.

The dtype is inferred separately for each measurement from its returned values. `Int64`,
`Float64`, `boolean`, and `string` describe the inferred pandas column types. `object` can
indicate mixed value types. These are observed types, not a declared device schema.

**Discovery dates.** `.replace("Z", "+00:00")` normalizes the UTC suffix before date parsing.
`datetime.fromisoformat(...)` turns timestamp text into a datetime.
`max(selected_start, discovery_stop - timedelta(days=7))` picks the later start. This caps
discovery at seven days even when the export selection spans several months. To inspect another
phase, change the selection endpoints and rerun selection and discovery. Increasing the
seven-day cap can require substantially more memory.

**Loading and grouping.** `load_sensor_export(...)` queries and collects records into memory.
Use the disk export function above for large selections. The nested `ExportFilters(...)` keeps
the chosen dates and sensor type only. `(sensor_type,)` is a tuple containing the variable's
value, not the text `"sensor_type"`. `.groupby("measurement")` yields each measurement name and
its rows. The list comprehension `[... for measurement, group in ...]` builds one summary row
per group.

`group["value"].tolist()` extracts the observed values. `pd.Series(...).convert_dtypes().dtype`
infers their Pandas type. `str(...)` turns that type into text for the table. `.nunique()`
counts distinct device names rather than observation rows. `columns=[...]` fixes the output
column names, including for an empty result. Expect a table of exact measurement names,
inferred types, and reporting-device counts. Discovery does not save files or change your
export settings.
