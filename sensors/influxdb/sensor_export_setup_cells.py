"""Authenticated export setup and selection cells."""


def cells() -> list[tuple[str, str]]:
    """Return ordered authenticated export setup and selection cells."""
    return [
        (
            "markdown",
            """
# Export authenticated IHV sensor data

Open `influx-private-sensor-export.ipynb` from an IHV checkout in your own kernel.
The default Sensor Data notebook uses the sanitized API and is a separate workflow.
Save personal edits under another filename. Previously exported files are retained.
The Hub image includes Python, `influxdb-client`, `pandas`, and `openpyxl`. For a local
checkout, install missing packages in our notebook kernel with
`%pip install influxdb-client pandas openpyxl`.

JupyterHub requires our usual sign-in. Raw exports also require your personal read token.
Do not use database administrator credentials.
The helper requires a personal `INFLUXDB_TOKEN` and uses no shared credential. \
It does not load the repository `.env`.

1. Inspect the available sensor types and blocks.
2. Set a UTC date range and optional filters.
3. Choose CSV, JSON, or Excel, then export.

## Tools used in this notebook

JupyterLab is the editor and output viewer. The Python kernel runs the code and holds
variables such as `filters` and `result` in memory.
Saved exports survive a kernel restart, but those variables do not.

| Tool | Role here |
| --- | --- |
| InfluxDB | Store sensor observations queried through the authenticated read-only route. |
| `influxdb-client` | Send database queries and read native response records. |
| Flux | Express the query built by the helper from `ExportFilters`. |
| Pandas (`pd`) | Hold batches and previews, then group values for measurement discovery. |
| openpyxl | Write Excel workbooks using write-only mode inside the exporter. |
| IPython display tools | Show tables and update one Markdown progress message in place. |
| Python standard library | Handle UTC dates, paths, settings, CSV/JSON, and temporary files. |
| Shared export helper | Filter, fetch batches, retain native values, and publish files. |
| Checked-in fleet map | Supply current device metadata for the catalog and filters. |

**How the tools connect.** The catalog supplies device names and current metadata.
`ExportFilters` stores our selection. The shared helper builds Flux queries, and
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
Use a personal read-only token whose scope permits the requested observations.
The notebook writes export files to our filesystem.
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
`display(catalog)` shows the device and metadata table to use for our filters.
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

# Supply a personal read token through hidden input, never a saved cell literal.
if not os.environ.get("INFLUXDB_TOKEN"):
    import getpass

    os.environ["INFLUXDB_TOKEN"] = getpass.getpass("Personal InfluxDB read token: ")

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
Use a short range first to check our selection before requesting a larger export.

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
Copy the exact names into our filter.

If we get `No fleet devices match the export filters`, check our names and combined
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
    ]
