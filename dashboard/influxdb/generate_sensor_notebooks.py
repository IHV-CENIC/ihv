"""Generate the audited public InfluxDB sensor notebook suite."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path


NOTEBOOK_DIR = Path(__file__).resolve().parents[1] / "sensor-notebooks"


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
    if (root / "dashboard/influxdb/sensor_notebook.py").is_file()
)
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from dashboard.influxdb import sensor_notebook as runtime  # noqa: E402
from dashboard.influxdb import sensor_notebook_sources as sources  # noqa: E402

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
The Hub image includes Python, `influxdb-client`, `pandas`, and `openpyxl`. For a local
checkout, install missing packages in your notebook kernel with
`%pip install influxdb-client pandas openpyxl`.

No login or private credentials are needed. The shared module uses the included public
read-only credential. It does not read the repository `.env` or private token overrides.

1. Inspect the available sensor types and blocks.
2. Set a UTC date range and optional filters.
3. Export the results to CSV, JSON, and Excel.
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
    root
    for root in candidate_roots
    if (root / "dashboard/influxdb/sensor_export.py").is_file()
)
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from dashboard.influxdb.sensor_export import (  # noqa: E402
    ExportFilters,
    load_sensor_export,
    sensor_catalog,
    write_sensor_export,
)

catalog = sensor_catalog()
display(catalog)
""",
            ),
            (
                "markdown",
                """
## Select observations

The start is inclusive and the stop is exclusive. Use ISO timestamps with `Z` or an explicit
UTC offset. Empty tuples include all available values. Filters combine with AND.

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
)
frame = load_sensor_export(filters)
print(f"Loaded {len(frame):,} observations")
display(frame.head(20))
""",
            ),
            (
                "markdown",
                """
## Save the exports

Each row contains a UTC timestamp, device name, sensor type, current block, measurement name,
and value. Timestamp text retains its UTC offset in all formats. An empty result still
exports column headers to CSV and Excel, and an empty list to JSON.

The Hub saves files under `~/sensor-exports`. A local checkout uses `tmp/sensor-exports`.
Each run uses a new directory. Existing files are never replaced. Excel supports at most \
1,048,575 observations plus the header. Use CSV or JSON for
larger results.
""",
            ),
            (
                "code",
                """
export_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
output_root = Path(
    os.environ.get("IHV_SENSOR_EXPORT_DIR", str(repo_root / "tmp/sensor-exports"))
)
output_dir = output_root / export_name
for extension in ("csv", "json", "xlsx"):
    destination = write_sensor_export(frame, output_dir / f"sensor-data.{extension}")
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
