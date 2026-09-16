"""Generate the audited public InfluxDB sensor notebook suite."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path


NOTEBOOK_DIR = Path(__file__).resolve().parents[2] / "notebooks/sensor-notebooks"


@dataclass(frozen=True)
class NotebookDefinition:
    """Define one small sensor exploration notebook."""

    filename: str
    title: str
    objective: str
    spec_expression: str
    expand_atmos41: bool = False


DEFINITIONS = (
    NotebookDefinition(
        "influx-EM500-CO2-915M-1.ipynb",
        "EM500 CO2 sensor 1",
        "Inspect one week of CO2, humidity, pressure, and temperature data.",
        'sources.sensor_notebook_spec("em500", "EM500-CO2-915M-1")',
    ),
    NotebookDefinition(
        "influx-EM500-CO2-915M-2.ipynb",
        "EM500 CO2 sensor 2",
        "Inspect one week of CO2, humidity, pressure, and temperature data.",
        'sources.sensor_notebook_spec("em500", "EM500-CO2-915M-2")',
    ),
    NotebookDefinition(
        "influx-EM500-CO2-915M-3.ipynb",
        "EM500 CO2 sensor 3",
        "Inspect one week of CO2, humidity, pressure, and temperature data.",
        'sources.sensor_notebook_spec("em500", "EM500-CO2-915M-3")',
    ),
    NotebookDefinition(
        "influx-EM500-CO2-915M-4.ipynb",
        "EM500 CO2 sensor 4",
        "Inspect one week of CO2, humidity, pressure, and temperature data.",
        'sources.sensor_notebook_spec("em500", "EM500-CO2-915M-4")',
    ),
    NotebookDefinition(
        "influx-EM500-CO2-915M-ALL.ipynb",
        "EM500 CO2 sensors 1-4",
        "Compare one week of CO2, humidity, pressure, and temperature across four devices.",
        'sources.sensor_notebook_spec(\n    "em500",\n'
        '    "EM500-CO2-915M-1",\n'
        '    "EM500-CO2-915M-2",\n'
        '    "EM500-CO2-915M-3",\n'
        '    "EM500-CO2-915M-4",\n'
        ")",
    ),
    NotebookDefinition(
        "influx-SDI-12-LS-ATMOS-41.ipynb",
        "ATMOS 41 weather station",
        "Decode and inspect one week of raw ATMOS 41 Gen2 observations from block I.",
        'sources.sensor_notebook_spec("atmos41")',
        expand_atmos41=True,
    ),
    NotebookDefinition(
        "influx-SE01-LS-1.ipynb",
        "SE01 soil sensor 1",
        "Inspect one week of soil conductivity, temperature, and water content.",
        'sources.sensor_notebook_spec("se01", "SE01-LS-1")',
    ),
    NotebookDefinition(
        "influx-SE01-LS-2.ipynb",
        "SE01 soil sensor 2",
        "Inspect one week of soil conductivity, temperature, and water content.",
        'sources.sensor_notebook_spec("se01", "SE01-LS-2")',
    ),
    NotebookDefinition(
        "influx-SE01-LS-3.ipynb",
        "SE01 soil sensor 3",
        "Inspect one week of soil conductivity, temperature, and water content.",
        'sources.sensor_notebook_spec("se01", "SE01-LS-3")',
    ),
    NotebookDefinition(
        "influx-SE01-LS-4.ipynb",
        "SE01 soil sensor 4",
        "Inspect one week of soil conductivity, temperature, and water content.",
        'sources.sensor_notebook_spec("se01", "SE01-LS-4")',
    ),
    NotebookDefinition(
        "influx-SE0X-LS.ipynb",
        "SE0X four-probe soil sensor",
        "Inspect one week of conductivity, temperature, and water content "
        "for all four probes.",
        'sources.sensor_notebook_spec("se0x", "SE0X-LS-1")',
    ),
    NotebookDefinition(
        "influx-SenseCAP-S2103-CO2-1.ipynb",
        "SenseCAP S2103 CO2 sensor 1",
        "Inspect one week of temperature, humidity, and CO2 data.",
        'sources.sensor_notebook_spec("sensecap", "SenseCAP-S2103-CO2-1")',
    ),
    NotebookDefinition(
        "influx-SenseCAP-S2103-CO2-2.ipynb",
        "SenseCAP S2103 CO2 sensor 2",
        "Inspect one week of temperature, humidity, and CO2 data.",
        'sources.sensor_notebook_spec("sensecap", "SenseCAP-S2103-CO2-2")',
    ),
)


def _source_lines(source: str) -> list[str]:
    """Split cell source without discarding newline boundaries."""
    return source.strip().splitlines(keepends=True)


def render_notebook(definition: NotebookDefinition) -> dict[str, object]:
    """Render one clean notebook document from an audited definition."""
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
    """Give generated notebooks stable cell identities and cleared execution state."""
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
    """Render the public export workflow with editable filters and three output formats."""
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
""",
            ),
            (
                "code",
                """
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import sys

candidate_roots = (
    Path(os.environ.get("NOTEBOOK_REPO_ROOT", Path.cwd())),
    Path.cwd(),
    *Path.cwd().parents,
)
repo_root = next(
    root for root in candidate_roots if (root / "sensors/influxdb/sensor_export.py").is_file()
)
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from sensors.influxdb.sensor_export import (  # noqa: E402
    ExportFilters,
    load_sensor_export,
    sensor_catalog,
    export_sensor_selection,
)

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
""",
            ),
            (
                "code",
                """
stop = datetime.now(timezone.utc)
filters = ExportFilters(
    start=(stop - timedelta(days=1)).isoformat(),
    stop=stop.isoformat(),
    sensor_types=(),  # Example: ("EM500-CO2-915M",)
    blocks=(),  # Example: ("P", "Cc")
    device_names=(),
    measurements=(),  # Example: ("device_frmpayload_data_co2",)
    slopes=(),  # Example: ("upslope",)
    labels=(),  # Copy exact labels from the catalog.
    latitude_range=None,  # Example: (38.45, 38.47)
    longitude_range=None,  # Example: (-122.91, -122.88)
    altitude_asl_m_range=None,  # Example: (30, 60), in meters above sea level.
)
print(f"Selection: {filters.start} to {filters.stop} (stop excluded)")
print("Run the export cell below to fetch and save this selection.")
""",
            ),
            (
                "markdown",
                """
## Save the exports

Long date ranges are fetched in daily batches and written to disk as they arrive.
The progress line shows completed batches and observations. Wait for the final file paths.
A failed export does not publish partial files. You can rerun the export cell to try again.
The preview shows only the first 20 observations; all matching observations are exported.

Each row contains a UTC timestamp, device name, sensor type, current block, measurement name,
and value. It also includes `slope`, `latitude`, `longitude`, `label`, and `altitude_asl_m`.
Coordinates are latitude and longitude in decimal degrees.
Altitude is in meters above sea level.
These fields describe the current fleet map, not historical positions.
Missing metadata stays empty.
Timestamp text retains its UTC offset in all formats. An empty result still
exports column headers to CSV and Excel, and an empty list to JSON.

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

""",
            ),
            (
                "code",
                """
export_formats = ("csv",)  # Choose any combination of "csv", "json", and "xlsx".

export_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
output_root = Path(
    os.environ.get("IHV_SENSOR_EXPORT_DIR", str(repo_root / "tmp/sensor-exports"))
)
output_dir = output_root / export_name
result = None  # Clear a previous result before starting a new export.
result = export_sensor_selection(
    filters,
    output_dir,
    formats=export_formats,
    progress=lambda batches, rows: print(
        f"Completed {batches} batches: {rows:,} observations", end="\\r", flush=True
    ),
)
print(f"\\nExported {result.observations:,} observations")
display(result.preview)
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
within your selected `start` and `stop`. It ignores the other selection filters.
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

""",
            ),
            (
                "code",
                """
import pandas as pd

sensor_type = "EM500-CO2-915M"
discovery_stop = datetime.fromisoformat(filters.stop.replace("Z", "+00:00"))
discovery_start = max(
    datetime.fromisoformat(filters.start.replace("Z", "+00:00")),
    discovery_stop - timedelta(days=7),
)
type_observations = load_sensor_export(
    ExportFilters(
        start=discovery_start.isoformat(),
        stop=discovery_stop.isoformat(),
        sensor_types=(sensor_type,),
        measurements=(),
    )
)
measurement_types = pd.DataFrame(
    [
        {
            "measurement": measurement,
            "dtype": str(pd.Series(group["value"].tolist()).convert_dtypes().dtype),
            "devices_reporting": group["device_name"].nunique(),
        }
        for measurement, group in type_observations.groupby("measurement")
    ],
    columns=["measurement", "dtype", "devices_reporting"],
)
display(measurement_types)
""",
            ),
        ],
    )


def main() -> int:
    """Regenerate every checked-in sensor notebook deterministically."""
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    expected_names = {definition.filename for definition in DEFINITIONS} | {EXPORT_FILENAME}
    existing_names = {path.name for path in NOTEBOOK_DIR.glob("*.ipynb")}
    unexpected = existing_names - expected_names
    if unexpected:
        names = ", ".join(sorted(unexpected))
        raise RuntimeError(f"Refusing to ignore unexpected sensor notebooks: {names}")

    for definition in DEFINITIONS:
        destination = NOTEBOOK_DIR / definition.filename
        document = render_notebook(definition)
        destination.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    (NOTEBOOK_DIR / EXPORT_FILENAME).write_text(
        json.dumps(render_export_notebook(), indent=1) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
