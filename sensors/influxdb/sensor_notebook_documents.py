"""Render clean sensor exploration and public export notebook documents.

The suite generator supplies audited definitions and writes the returned JSON.
This owner keeps template source, filename-based cell identities, kernel metadata,
and cleared execution state together. Rendering makes no queries or file writes.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING


@dataclass(frozen=True)
class NotebookDefinition:
    """Keep the immutable input fields for one sensor exploration document.

    Attributes:
        filename: Output filename used to derive stable cell identities.
        title: Heading displayed in the notebook.
        objective: Exploration goal displayed below the heading.
        spec_expression: Python source that selects the runtime sensor contract.
        expand_atmos41: Whether the execution cell decodes raw ATMOS values.
    """

    filename: str
    title: str
    objective: str
    spec_expression: str
    expand_atmos41: bool = False


def _source_lines(source: str) -> list[str]:
    """Strip outer whitespace and retain line endings inside each cell.

    Args:
        source: Markdown or Python source for one notebook cell.

    Returns:
        Ordered source lines, or an empty list for blank source.
    """
    return source.strip().splitlines(keepends=True)


def render_notebook(definition: NotebookDefinition) -> dict[str, object]:
    """Render sensor instructions, setup, and execution as three clean cells.

    Args:
        definition: Audited filename, display text, and sensor selection source.

    Returns:
        Notebook JSON with stable cell IDs and no execution history.

    Expand raw ATMOS observations only when the definition requests it.
    """
    markdown = f"""
# {definition.title}

Objective: {definition.objective}

The shared runtime uses the public read-only InfluxDB route, organization
`Iron Horse Vineyards`, and bucket `ihv`. Its included token cannot write; set
`INFLUXDB_TOKEN` or the other `INFLUXDB_*` variables only when an override is needed.

Dependencies: `influxdb-client`, `pandas`, and `matplotlib`.
"""
    setup = f"""
from pathlib import Path
import sys

candidate_roots = (Path.cwd(), *Path.cwd().parents)
repo_root = next(
    root
    for root in candidate_roots
    if (root / "sensors/influxdb/sensor_notebook.py").is_file()
)
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from sensors.influxdb import sensor_notebook as runtime  # noqa: E402
from sensors.influxdb import sensor_notebook_sources as sources  # noqa: E402

spec = {definition.spec_expression}
range_start = "-1w"
runtime.describe_source(spec)
"""
    load_expression = "runtime.load_sensor_frame(spec, range_start=range_start)"
    if definition.expand_atmos41:
        load_expression = f"sources.expand_atmos41_frame({load_expression})"
    execution = f"""
frame = {load_expression}
display(frame.head(200))
runtime.plot_sensor_frame(frame, title=spec.title)
"""
    return _render_cells(
        definition.filename,
        [("markdown", markdown), ("code", setup), ("code", execution)],
    )


def _render_cells(filename: str, cells: list[tuple[str, str]]) -> dict[str, object]:
    """Give ordered template cells stable identities and cleared execution state.

    Args:
        filename: Identity seed combined with each cell's zero-based index.
        cells: Ordered cell kinds and source text.

    Returns:
        Notebook format 4.5 JSON with Python 3 kernel metadata. Code cells have
        no execution count or outputs. Other cell kinds retain source and metadata.
    """
    return {
        "cells": [
            {
                "cell_type": kind,
                **({"execution_count": None} if kind == "code" else {}),
                "id": sha256(f"{filename}:{index}".encode()).hexdigest()[:16],
                "metadata": {},
                **({"outputs": []} if kind == "code" else {}),
                "source": _source_lines(source),
            }
            for index, (kind, source) in enumerate(cells)
        ],
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "version": "3"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


EXPORT_FILENAME = "influx-sensor-export.ipynb"


def render_export_notebook() -> dict[str, object]:
    """Render public export instructions, selection cells, and measurement discovery.

    Returns:
        Clean notebook JSON for CSV, JSON, and Excel exports with editable filters.

    Preserve the public read-only access contract and default one-day selection.
    The generator writes this document as ``EXPORT_FILENAME``.
    """
    return _render_cells(
        EXPORT_FILENAME,
        [
            (
                "markdown",
                """
# Export public IHV sensor data

Use the Sensor Data profile in JupyterHub, or open this notebook from an IHV checkout.
The Hub refreshes `sensor-data-export.ipynb` on every launch. Save custom edits under
another filename if you want to keep them. Previously exported files are retained.
The Hub image includes Python, `influxdb-client`, `pandas`, and `openpyxl`. For a local
checkout, install missing packages in your notebook kernel with
`%pip install influxdb-client pandas openpyxl`.

JupyterHub requires your usual sign-in. No private database credentials are needed.
The shared module uses the included public read-only credential. \
It does not read the repository `.env` or private token overrides.

1. Inspect the available sensor types and blocks.
2. Set a UTC date range and optional filters.
3. Choose CSV, JSON, or Excel, then export.

## Tools used in this notebook

JupyterLab is the editor and output viewer. The Python kernel runs the code and holds
variables such as `filters` and `result` in memory.
Saved exports survive a kernel restart, but those variables do not.

| Tool | Role here |
| --- | --- |
| InfluxDB | Store sensor observations queried through the public read-only route. |
| `influxdb-client` | Send database queries and read native response records. |
| Flux | Express the query built by the helper from `ExportFilters`. |
| Pandas (`pd`) | Hold batches and previews, then group values for measurement discovery. |
| openpyxl | Write Excel workbooks using write-only mode inside the exporter. |
| IPython display tools | Show tables and update one Markdown progress message in place. |
| Python standard library | Handle UTC dates, paths, settings, CSV/JSON, and temporary files. |
| Shared export helper | Filter, fetch batches, retain native values, and publish files. |
| Checked-in fleet map | Supply current device metadata for the catalog and filters. |

**How the tools connect.** The catalog supplies device names and current metadata.
`ExportFilters` stores your selection. The shared helper builds Flux queries, and
`influxdb-client` retrieves observations from InfluxDB in bounded date windows.
The exporter writes each returned batch to the requested files and retains a small preview.
IPython shows progress and the final paths. This notebook exports raw records for later
analysis.
It does not decode matric responses, apply sensor quality exclusions, or create charts.

**Memory and file writing.** `export_sensor_selection(...)` writes batches as they arrive,
so the full selection need not fit in memory. `load_sensor_export(...)` instead combines
its selection in memory. The discovery cell uses that function with a seven-day cap.
CSV and JSON use Python's built-in writers. Excel uses openpyxl and splits large selections
across workbooks. The helper publishes the files only after all batches and formats succeed.

**Files and access.** CSV, JSON, and XLSX are output formats, not three separate data sources.
The public read-only credential permits queries and cannot write observations to InfluxDB.
The notebook writes export files to your filesystem.
Fleet labels describe current metadata, while timestamps identify when observations were
recorded.
An exported value remains a reported sensor value, not a verified physical measurement.

**Reading the code.** `#` starts a comment, and `=` assigns a value to a variable.
`object.method(...)` calls a function attached to an object.
Parentheses let one command span several lines. Indented lines belong to the preceding
`if`, `for`, or `def` block. Run the cells from top to bottom after a kernel restart.
Saved output does not restore variables in a new kernel.

**Installation command.** `%pip install influxdb-client pandas openpyxl` installs packages
into the current notebook kernel's environment. Run it in a code cell only if packages
are missing. `influxdb-client` reads InfluxDB, `pandas` handles tables, and `openpyxl`
writes Excel files.

**Setup syntax.** `from module import name` imports selected tools.
`Path.cwd()` means the current working folder, and `Path(...) / "folder"` joins paths.
`os.environ.get(name, default)` reads a setting or uses its default.
The `*` in `*Path.cwd().parents` expands parent folders into the candidate tuple.
`next(...)` chooses the first matching helper folder. If none matches, it raises
`StopIteration`. Use the Sensor Data profile or open the notebook inside an IHV checkout.
`sys.path.insert(0, ...)` makes that folder the first import search location.
`# noqa: E402` tells Ruff that these imports intentionally follow path setup.

`catalog = sensor_catalog()` reads the checked-in fleet map, not observation data.
`display(catalog)` shows the device and metadata table to use for your filters.
""",
            ),
            (
                "code",
                """
# Standard-library tools supply timezone-aware dates, durations, paths, and imports.
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import sys

# Search the configured helper checkout, current folder, and parent folders in order.
candidate_roots = (
    Path(os.environ.get("NOTEBOOK_REPO_ROOT", Path.cwd())),
    Path.cwd(),
    # * expands the parent folders into separate entries in this search tuple.
    *Path.cwd().parents,
)
# Select the first folder containing the shared export helper.
repo_root = next(
    root for root in candidate_roots if (root / "sensors/influxdb/sensor_export.py").is_file()
)
# Put that folder on Python's import path before importing the sensors package.
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

# Import the filter class and shared catalog, preview, and disk-export functions.
from sensors.influxdb.sensor_export import (  # noqa: E402
    ExportFilters,
    load_sensor_export,
    sensor_catalog,
    export_sensor_selection,
)

# Read the checked-in fleet catalog. This does not fetch sensor observations.
catalog = sensor_catalog()
display(catalog)
""",
            ),
            (
                "markdown",
                """
## Select observations

Edit the `ExportFilters(...)` values in the next code cell, then run that cell.
The default selection covers the last 24 hours for all devices in the catalog.

### Date range

`start` is inclusive and `stop` is exclusive. The start must be earlier than the stop.
Use full ISO timestamps with `Z` for UTC or an explicit UTC offset.
For one UTC calendar day, use `start="2026-09-14T00:00:00Z"` and
`stop="2026-09-15T00:00:00Z"`. Midnight on September 15 is excluded.
`"2026-09-14T08:00:00-07:00"` is equivalent to `"2026-09-14T15:00:00Z"`.
For the last seven days, change `timedelta(days=1)` to `timedelta(days=7)`.
Use a short range first to check your selection before requesting a larger export.

### Optional filters

| Filter | Selects | Example |
| --- | --- | --- |
| `sensor_types` | Catalog `sensor_type` | `("EM500-CO2-915M",)` |
| `blocks` | Current block labels from the catalog's `block` column | `("P", "Cc")` |
| `device_names` | Catalog `device_name` | `("EM500-CO2-915M-1",)` |
| `measurements` | Canonical measurement names | `("device_frmpayload_data_co2",)` |
| `slopes` | Catalog `slope` | `("upslope", "downslope")` |
| `labels` | Catalog `label` | `("CO₂ Sensor - P",)` |
| `latitude_range` | Latitude in decimal degrees | `(38.45, 38.47)` |
| `longitude_range` | Longitude in decimal degrees | `(-122.91, -122.88)` |
| `altitude_asl_m_range` | Altitude in meters above sea level | `(30, 60)` |

Numeric ranges include both endpoints. Use `(minimum, maximum)` or `None` for no restriction.
Devices with missing metadata do not match an active filter on that field.
All metadata comes from the current fleet map. A slope is a category, not an angle.
Latitude and longitude ranges together select a rectangular area.
For western longitudes, the more negative number comes first.

Use Python tuples of quoted names for category filters. `()` applies no category restriction.
Keep the trailing comma for one value: `("P",)`. `("P")` is a string, not a tuple.
For multiple values, use `("P", "Cc")`. Names must match exactly, including capitalization.
Wildcards, partial names, regular expressions, and comparisons such as `">400"` are not
supported.

Values within one filter combine with OR. Different filters combine with AND.
For example, these settings select CO2 observations from EM500 devices in either P or Cc:

```python
sensor_types=("EM500-CO2-915M",),
blocks=("P", "Cc"),
device_names=(),
measurements=("device_frmpayload_data_co2",),
```

Copy those settings into `ExportFilters(...)`, keeping the `start` and `stop` arguments.
To select one device, set `device_names=("EM500-CO2-915M-1",)` and clear the other
device-selection filters. Otherwise, that device must match all selected metadata filters.
To select CO2 and temperature together, use:

```python
measurements=("device_frmpayload_data_co2", "device_frmpayload_data_temperature"),
```

Measurement names depend on the sensor family. The catalog lists devices, types, and blocks,
but not measurements.
To find measurement names, run the measurement discovery cell below. \
Copy the exact names into your filter.

If you get `No fleet devices match the export filters`, check your names and combined
selections against the catalog.
Zero observations means the selected devices have no matching observations in that interval.
Check the measurement names or try another date range, then rerun the selection and export
cells.

Block labels come from the current checked-in fleet map. They do not prove a device's
location at the observation time. Sensor types use fleet application names, with the SE01
family grouped as `SE01-LS`. Canonical measurement names and raw values remain unchanged.

**Date commands.** `datetime.now(timezone.utc)` captures a timezone-aware UTC endpoint.
`timedelta(days=1)` represents a duration of 24 hours.
Subtracting it from `stop` gives the default start. `.isoformat()` converts each endpoint
into timestamp text with its UTC offset. To use fixed dates, replace the expressions
assigned to `start=` and `stop=` with quoted timestamp strings.
The variable `stop` is a datetime, while `filters.stop` is the formatted string in the
settings.

**Filter syntax.** `ExportFilters(...)` creates a settings object using named arguments.
`()` is an empty tuple, and `None` means no numeric range is supplied.
A category tuple such as `("P", "Cc")` contains alternative names.
A numeric tuple such as `(30, 60)` supplies an inclusive interval rather than two alternatives.
`f"...{filters.start}..."` inserts the actual setting into the printed selection message.
This cell only defines settings and prints the interval. It does not query or save data.
""",
            ),
            (
                "code",
                """
# Capture one UTC endpoint, so both dates refer to the same moment.
stop = datetime.now(timezone.utc)
# Build the selection settings. No database query runs in this cell.
filters = ExportFilters(
    # Subtract 24 hours and format a timestamp with an explicit UTC offset.
    start=(stop - timedelta(days=1)).isoformat(),
    stop=stop.isoformat(),
    # Empty category tuples keep all values. Named categories must match exactly.
    sensor_types=(),  # Example: ("EM500-CO2-915M",)
    blocks=(),  # Example: ("P", "Cc")
    device_names=(),
    measurements=(),  # Example: ("device_frmpayload_data_co2",)
    slopes=(),  # Example: ("upslope",)
    labels=(),  # Copy exact labels from the catalog.
    # None disables a numeric range. A two-value tuple includes both endpoints.
    latitude_range=None,  # Example: (38.45, 38.47)
    longitude_range=None,  # Example: (-122.91, -122.88)
    altitude_asl_m_range=None,  # Example: (30, 60), in meters above sea level.
)
# Print the chosen interval so you can review it before exporting.
print(f"Selection: {filters.start} to {filters.stop} (stop excluded)")
print("Run the export cell below to fetch and save this selection.")
""",
            ),
            (
                "markdown",
                """
## Save the exports

Long date ranges are fetched in daily batches and written to disk as they arrive.
The progress display says `Exporting` while work continues and shows completed/total batches.
Its percentage measures the selected date range already exported, not a known fraction of rows.
Batches count planned daily windows. Timeout retries can split a window into smaller queries.
The planned total stays fixed, and a window completes only after all its pieces are written.
The observation total is estimated from the record rate in the time range exported so far.
The `~` marks an estimate. Gaps and changing reporting rates can make this estimate change.
The estimate appears after the first nonempty interval. No separate full-range count is needed.
`Finalizing files` means writing continues. Only `Export complete` confirms published files.
Wait for the final file paths.

Batching settings come from the selected `start` and `stop`, not `export_formats`.
Each query covers at most 24 hours. The last batch can be shorter.
Each query has a two-minute timeout. Timed-out windows split in half automatically.
Windows of one hour or less are not split further. A remaining query failure stops the export.
These limits are set by the shared exporter. `status` only controls the progress display.
A failed export does not publish partial files. You can rerun the export cell to try again.
The preview shows only the first 20 observations; all matching observations are exported.

Each row contains a UTC timestamp, device name, sensor type, current block, measurement name,
and value. It also includes `slope`, `latitude`, `longitude`, `label`, and `altitude_asl_m`.
Coordinates are latitude and longitude in decimal degrees.
Altitude is in meters above sea level.
These fields describe the current fleet map, not historical positions.
Missing metadata stays empty.
The export also includes `value_type` and `source_tags_json`.
`value_type` is the database's native type, such as `double`, `long`, or `string`.
`source_tags_json` retains the original series tags, \
including the device and application names.
These tags can distinguish source records that share a timestamp, measurement, and value.
The export keeps those records separate. \
It does not remove sensor sentinels or decode raw responses.
UTC timestamps retain nanosecond precision when the database supplies it.
Timestamp text retains its UTC offset in all formats. An empty result still
exports column headers to CSV and Excel, and an empty list to JSON.

Historical readings hidden by database field metadata became queryable \
after the October 4, 2026 repair.
New exports include the recovered readings. Saved exports do not refresh automatically.

The Hub saves files under `~/sensor-exports`. A local checkout uses `tmp/sensor-exports`.
Each run uses a new directory. Existing files are never replaced.

Set `export_formats` in the next cell to choose the files to generate:

- `("csv",)` generates CSV only (the default).
- `("xlsx",)` generates Excel only.
- `("csv", "xlsx")` generates CSV and Excel.
- `("csv", "json", "xlsx")` generates all three formats.

Keep the comma when choosing a single format. Each printed path is one generated file.
Existing exports from earlier runs remain in their original directories.

Each Excel workbook holds at most 1,048,575 observations plus its header.
Larger Excel exports split into `sensor-data-part-001.xlsx`, `sensor-data-part-002.xlsx`,
and so on. Every part repeats the column headers and preserves observation order.
Smaller Excel exports use `sensor-data.xlsx`. CSV and JSON each remain a single file.

**Output path commands.** `strftime("%Y%m%dT%H%M%S%fZ")` formats a UTC timestamp for a
folder name.
The fields represent year, month, day, hour, minute, second, and microsecond.
The `T` and `Z` are literal characters. `output_root / export_name` joins path components.
`IHV_SENSOR_EXPORT_DIR` selects the root when the environment variable is set.
The Hub sets it to `/home/jovyan/sensor-exports`.
To override it in this kernel, set an absolute path before running the save cell:

```python
os.environ["IHV_SENSOR_EXPORT_DIR"] = "/home/jovyan/sensor-exports"
```

`Path(...)` here does not expand a literal `~`. Use the full path for an override.
The exporter creates the new run directory. It rejects an existing directory with the same
name.

**Progress callback syntax.** `display(..., display_id=True)` returns a handle for one
output area.
`def show_export_progress(state):` defines a function that receives the export's current state.
`.update(Markdown(state.message()))` replaces the text in that area.
`status=show_export_progress` passes the function itself. Adding `()` would call it
immediately.
The exporter calls the function during the export, including finalization and completion.
The daily window and timeout limits are set in the helper, not arguments in this cell.
The row count so far is exact. The projected full-range total is approximate until
finalization.

**Export and result commands.** `result = None` clears the previous result reference.
`export_sensor_selection(...)` fetches records and writes the selected file formats.
This call runs in the notebook kernel. Keep the server running until it completes.
It has no disk checkpoint resume like the analysis cache.
A rerun starts a new export in a new folder.
`display(result.preview)` shows at most the first 20 rows after completion.
`for destination in result.paths:` prints each completed file path.
The expected result is a completion message, a preview table, and the saved paths.

""",
            ),
            (
                "code",
                """
# Markdown formats progress text. display() returns a handle when display_id=True.
from IPython.display import Markdown, display

# Keep the comma for a one-item tuple. Add other format names inside the tuple.
export_formats = ("csv",)  # Choose any combination of "csv", "json", and "xlsx".

# Use UTC date/time plus microseconds to give each export a new directory name.
export_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
# The Hub config sets this environment variable to the persistent sensor-exports folder.
output_root = Path(
    os.environ.get("IHV_SENSOR_EXPORT_DIR", str(repo_root / "tmp/sensor-exports"))
)
# The Path / operator joins the output folder and this export's directory name.
output_dir = output_root / export_name
result = None  # Clear a previous result before starting a new export.

# Create one output area that the callback updates instead of adding many messages.
progress_display = display(Markdown("Starting export..."), display_id=True)


# Define the callback. The exporter passes a progress state to this function.
def show_export_progress(state):
    # Render the exporter's current counts, estimate, phase, and completion message.
    progress_display.update(Markdown(state.message()))


# Fetch daily windows and stream requested formats to disk with bounded memory.
result = export_sensor_selection(
    filters,
    output_dir,
    formats=export_formats,
    # Pass the function itself, without (). The exporter calls it as work progresses.
    status=show_export_progress,
)
# This code is reached only after all batches and file publication succeed.
print("Saved files (export complete):")
display(result.preview)
# Print every completed file path, including all parts of a large Excel export.
for destination in result.paths:
    print(destination)
""",
            ),
            (
                "markdown",
                """
## Try another selection

To export only CO2 observations from block P, set `blocks=("P",)` and
`measurements=("device_frmpayload_data_co2",)`. Run the selection and export cells again.
If no devices match, check the catalog. If no observations match, try a recent date range.

### List a sensor type's measurements and dtypes

Change `sensor_type` below to an exact value from the catalog's `sensor_type` column.
The cell lists the combined measurements observed across all devices of that sensor type
within at most the last seven days of your selected `start` and `stop`.
It ignores the other selection filters.
Expand the date range to find measurements that devices report less often.
An empty table means no observations matched.

`devices_reporting` counts devices with an observation for that measurement in the interval.
Measurement coverage can differ within a catalog sensor type and date range.
For EM500-CO2 devices, battery reports have a separate schedule: on network join and
about once per day. Routine sensor packets need not contain a battery field.
See the [Milesight uplink reference][em500-uplink].

[em500-uplink]: https://www.milesight.com/products/docs/en/em500-co2/\
protocol/em500/em500-co2-uplink.html
Use a range of several days to discover infrequently reported measurements.
A missing measurement does not by itself prove a sensor or ingestion fault.


The dtype is inferred separately for each measurement from its returned values.
`Int64`, `Float64`, `boolean`, and `string` describe the inferred pandas column types.
`object` can indicate mixed value types.
These are observed types, not a declared device schema.

**Discovery dates.** `.replace("Z", "+00:00")` normalizes the UTC suffix before date parsing.
`datetime.fromisoformat(...)` turns timestamp text into a datetime.
`max(selected_start, discovery_stop - timedelta(days=7))` picks the later start.
This caps discovery at seven days even when the export selection spans several months.
To inspect another phase, change the selection endpoints and rerun selection and discovery.
Increasing the seven-day cap can require substantially more memory.

**Loading and grouping.** `load_sensor_export(...)` queries and collects records into memory.
Use the disk export function above for large selections.
The nested `ExportFilters(...)` keeps the chosen dates and sensor type only.
`(sensor_type,)` is a tuple containing the variable's value, not the text `"sensor_type"`.
`.groupby("measurement")` yields each measurement name and its rows.
The list comprehension `[... for measurement, group in ...]` builds one summary row per group.

`group["value"].tolist()` extracts the observed values.
`pd.Series(...).convert_dtypes().dtype` infers their Pandas type.
`str(...)` turns that type into text for the table.
`.nunique()` counts distinct device names rather than observation rows.
`columns=[...]` fixes the output column names, including for an empty result.
Expect a table of exact measurement names, inferred types, and reporting-device counts.
Discovery does not save files or change your export settings.

""",
            ),
            (
                "code",
                """
# Pandas groups the small discovery selection and infers types from observed values.
import pandas as pd

# Copy an exact sensor_type from the catalog. Other selection filters are ignored here.
sensor_type = "EM500-CO2-915M"
# Normalize Z to +00:00, then parse the selected endpoint as an aware datetime.
discovery_stop = datetime.fromisoformat(filters.stop.replace("Z", "+00:00"))
# Limit discovery to the last seven days or the selected start, whichever is later.
discovery_start = max(
    datetime.fromisoformat(filters.start.replace("Z", "+00:00")),
    discovery_stop - timedelta(days=7),
)
# This helper collects the selected observations in memory, unlike the disk exporter.
type_observations = load_sensor_export(
    ExportFilters(
        start=discovery_start.isoformat(),
        stop=discovery_stop.isoformat(),
        # The trailing comma makes a one-item tuple containing this sensor type.
        sensor_types=(sensor_type,),
        measurements=(),
    )
)
# Build one table row per measurement observed during the discovery interval.
measurement_types = pd.DataFrame(
    [
        {
            "measurement": measurement,
            # Infer a Pandas dtype from values, independently for this measurement.
            "dtype": str(pd.Series(group["value"].tolist()).convert_dtypes().dtype),
            # Count distinct devices that reported at least one value in this group.
            "devices_reporting": group["device_name"].nunique(),
        }
        # Iterate over measurement names and their corresponding groups of observations.
        for measurement, group in type_observations.groupby("measurement")
    ],
    # Retain these column headers even when the discovery result has no rows.
    columns=["measurement", "dtype", "devices_reporting"],
)
display(measurement_types)
""",
            ),
            (
                "markdown",
                r"""
## Inspect and clean a working copy

The exporter preserves raw values, native types, original tags, and source timestamps.
It does not correct units, remove sensor fault codes, or collapse repeated records.
Use the analysis notebook for the shared sensor decoding and quality policy.
A cleaning operation changes a derived table, not the saved raw export.

The examples below are optional. Copy a fenced block into a new code cell when needed.
The preview examples require a completed export and its `result` in the current kernel.
They operate on at most the first 20 exported observations.
Preview counts cannot establish whole-export coverage or total missingness.
An empty selection or a preview without the chosen measurement can produce an empty table.
After a kernel restart, use the analysis notebook to open a saved export rather than
rerunning a large export merely to recover its preview.

### Inspect types, timestamps, and missing values

```python
import pandas as pd

# Work on a copy. Retain the original timestamp and value columns for comparison.
preview_table = result.preview.copy()
preview_table["time"] = pd.to_datetime(
    preview_table["timestamp"], format="ISO8601", utc=True, errors="coerce",
)
display(preview_table.dtypes)
display(preview_table.isna().sum())
display(preview_table.head())
```

`.dtypes` reports each column's current type. `.isna().sum()` counts missing cells.
The native `value` column may mix numbers and strings because measurements differ.
`value_type` records the source database type, which is distinct from the Pandas dtype.
An empty string is not automatically a missing value in an in-memory table.
`errors="coerce"` makes invalid timestamp text missing in the new `time` column.
It does not delete rows or overwrite `timestamp`.
UTC parsing preserves instants. Converting them to local time later changes their display,
not when the observation occurred.

### Parse one known numeric measurement and retain conversion failures

```python
# Restrict conversion to CO2 readings. Raw matric responses contain more than one field.
co2_table = preview_table.loc[
    preview_table["measurement"].eq("device_frmpayload_data_co2"),
    ["time", "device_name", "block", "measurement", "value",
     "value_type", "source_tags_json"],
].copy()
co2_table["co2_numeric"] = pd.to_numeric(co2_table["value"], errors="coerce")
co2_table["time_valid"] = co2_table["time"].notna()
co2_table["value_parsed"] = co2_table["co2_numeric"].notna()
display(co2_table)

# This creates candidates for numeric analysis while keeping the audit table intact.
co2_candidates = co2_table.loc[
    co2_table["time_valid"] & co2_table["value_parsed"],
].copy()
display(co2_candidates)
```

`.eq(...)` produces a row mask. `.loc[mask, columns]` selects rows and columns together.
`pd.to_numeric(...)` converts numeric text and makes conversion failures missing.
`value_parsed` means conversion succeeded. It does not check finiteness, units, fault codes,
or physical accuracy. Apply the shared decoder before treating values as accepted readings.
Do not convert the entire mixed `value` column blindly. A response such as `0.0 14.0`
is a multi-field record, not a malformed single number.
A zero reading is not automatically missing. A large reading needs a sensor-specific check.

### Inspect repeated keys before deciding what is a duplicate

```python
# Highlight repeated logical-key candidates without removing any source records.
same_key_rows = preview_table.loc[
    preview_table.duplicated(
        subset=["device_name", "measurement", "time"], keep=False,
    ),
]
display(same_key_rows)

# Full-row repetition is a separate diagnostic, including native tags and values.
display(preview_table.loc[preview_table.duplicated(keep=False)])
```

`keep=False` marks every row participating in a repeated key, including the first.
Rows can share a device, timestamp, and measurement but have different tags or values.
Shared timestamps across different devices are normal.
Do not call `drop_duplicates("timestamp")` on sensor data.
Choose the record-identity rule first and retain conflicts for review.
The analysis decoder handles known aliases and native tag copies under its explicit key policy.

Missing block labels or coordinates affect location filters, not whether a raw value was
reported.
Replace missing labels with display text only in a presentation copy.
Do not invent coordinates, fill missing measurements with zero, or adjust probes to force
agreement.
Save any cleaned dataset under a new name with its cleaning rules and exclusion counts.
For the full 11 GB export, use the analysis notebook's lazy Parquet queries and disk cache.
Avoid loading the entire CSV into Pandas for these examples.
""",
            ),
            (
                "markdown",
                r"""
## Manipulate the catalog and preview tables

A DataFrame is a table with labelled rows and columns.
The catalog describes current devices. The preview contains a small sample of reported
observations.
The examples below follow the cleaning examples above and create separate views.
They do not change `filters`, publish another export, or modify the saved files.

### Filter, select, rename, and sort catalog columns

```python
# Select current devices in either listed block, keeping only useful display columns.
catalog_view = catalog.loc[
    catalog["block"].isin(["P", "Cc"]),
    ["device_name", "sensor_type", "block", "slope", "label"],
].copy()

# Change a presentation label and row order, without changing catalog join keys.
catalog_view = catalog_view.rename(columns={"label": "display_label"})
catalog_view["display_label"] = catalog_view["display_label"].replace("", pd.NA)
catalog_view["display_label"] = catalog_view["display_label"].fillna("(missing label)")
catalog_view = catalog_view.sort_values(
    ["block", "device_name"],
).reset_index(drop=True)
display(catalog_view)
```

`.isin(...)` accepts either listed block. Combine row masks with `&` for AND or `|` for OR.
Put each comparison in parentheses before combining masks.
`.rename(columns={old: new})` changes a column label.
`.fillna(...)` supplies display text only for the copied label column here.
`.sort_values(...)` orders rows by the listed columns.
`.reset_index(drop=True)` replaces the old row labels with a sequential counter.

### Group counts and summarize a selected numeric view

```python
# Catalog counts describe devices, not observations or reporting frequency.
counts_by_block = catalog.groupby(
    ["block", "sensor_type"], dropna=False,
).agg(devices=("device_name", "nunique"))
display(counts_by_block.sort_values("devices", ascending=False))

# Preview summaries describe only the parsed CO2 candidates in this small sample.
co2_summary = co2_candidates.groupby("device_name", dropna=False).agg(
    rows=("co2_numeric", "count"),
    median=("co2_numeric", "median"),
    lowest=("co2_numeric", "min"),
    highest=("co2_numeric", "max"),
)
display(co2_summary)
```

`.groupby(...)` collects rows with the same labels.
Named `.agg(...)` arguments pair an input column with an operation and name the output.
`nunique` counts distinct devices. `count` counts nonmissing numeric cells.
`dropna=False` keeps groups with missing labels.
The exported preview is the first 20 rows, not a random sample of the selected time range.
Its medians and device counts cannot stand in for full-range statistics.

### Add derived columns without losing the raw values

```python
# Align each row with its device's median from this preview, then calculate a difference.
co2_derived = co2_candidates.copy()
co2_derived["device_preview_median"] = co2_derived.groupby(
    "device_name",
)["co2_numeric"].transform("median")
co2_derived["difference_from_preview_median"] = (
    co2_derived["co2_numeric"] - co2_derived["device_preview_median"]
)
display(co2_derived)
```

`.transform(...)` returns one value per input row, aligned to the original index.
It lets a group statistic sit beside each observation.
The difference describes this preview. It is not a calibration offset or a correction.
`value`, native tags, and the parsed numeric column remain available for comparison.

### Pivot observations into columns and melt them back into rows

```python
# A pivot requires a unique key for each output cell. Stop rather than hiding conflicts.
if co2_candidates.duplicated(subset=["time", "device_name"]).any():
    print("Inspect repeated time/device keys before pivoting this raw preview.")
else:
    co2_wide = co2_candidates.pivot(
        index="time", columns="device_name", values="co2_numeric",
    ).sort_index()
    display(co2_wide)
    co2_long = co2_wide.rename_axis("time").reset_index().melt(
        id_vars="time", var_name="device_name", value_name="co2_numeric",
    )
    display(co2_long.head(20))
```

`.pivot(...)` makes timestamps the rows and devices the columns.
`.melt(...)` reverses the layout into one time/device/value row per cell.
It also includes missing cells introduced by the wide layout.
Use the decoded analysis tables for full-series comparisons and temporal aggregation.
Keep measurement names and units separate when reshaping several different channels.
For metadata joins, use `.merge(..., on="device_name", how="left", validate="many_to_one")`
with a device catalog that has one row per device. Validation prevents accidental row
multiplication.
""",
            ),
            (
                "markdown",
                r"""
## Split matric potential and temperature into separate columns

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

### Separate fields from export preview records

After an export completes, use its small preview. The preview can contain no matric
responses if other measurements occupy its first rows. Use the analysis notebook's
cached-record example to inspect any chosen matric logger across the saved CSV.

```python
# Work on the bounded preview, not the whole CSV.
preview_for_split = result.preview.copy()
response_preview = preview_for_split.loc[
    preview_for_split["device_name"].astype("string").str.startswith("SDI-12-", na=False)
    & preview_for_split["measurement"].isin([
        "device_frmpayload_data_data_sum", "device_frmpayload_data_datas_sum",
    ]),
    ["timestamp", "device_name", "measurement", "value"],
].copy()
```

`.str.startswith(...)` filters matric loggers and `.isin(...)` selects response measurements.
An empty `response_preview` means these records are absent from the small preview; it says
nothing about the full export.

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
""",
            ),
        ],
    )


def render_analysis_notebook() -> dict[str, object]:
    """Render the local CSV analysis workflow with stable IDs and clean outputs."""
    if TYPE_CHECKING or __package__:
        from .sensor_csv_analysis_notebook import ANALYSIS_FILENAME, analysis_cells
    else:
        from sensor_csv_analysis_notebook import ANALYSIS_FILENAME, analysis_cells
    return _render_cells(ANALYSIS_FILENAME, analysis_cells())
