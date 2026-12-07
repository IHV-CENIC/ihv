"""Compose public and authenticated sensor export notebooks."""

from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from . import (
        sensor_export_setup_cells,
        sensor_export_execution_cells,
        sensor_export_reference_cells,
    )
    from .sensor_notebook_documents import render_cells
else:
    import sensor_export_setup_cells
    import sensor_export_execution_cells
    import sensor_export_reference_cells
    from sensor_notebook_documents import render_cells


EXPORT_FILENAME = "influx-sensor-export.ipynb"
PRIVATE_EXPORT_FILENAME = "influx-private-sensor-export.ipynb"


def render_export_notebook() -> dict[str, object]:
    """Render the credential-free sanitized export workflow used by the Hub."""
    return render_cells(
        EXPORT_FILENAME,
        [
            (
                "markdown",
                """
# Export public sensor readings

This notebook uses the sanitized anonymous API. No account, token, or private configuration
is needed. Each row contains `time`, `sensor`, `measurement`, and numeric `value` by default.
Sensors use stable public aliases. Personal `INFLUXDB_TOKEN` settings are ignored by this
public client.

For approved device metadata, add `include_metadata=True` to the export cell's
`load_public_readings` call. This adds `device_name`, `dev_eui`, `block`, `label`, `slope`,
`fix`, `description`, `application_name`, `latitude`, `longitude`, and `altitude_asl_m`.
The lookup applies across all inventory devices and supported measurements. Metadata describes
the inventory snapshot at API deployment. Missing values remain null. Unmatched devices and
PurpleAir readings return null inventory metadata. Existing sensor aliases stay unchanged.
The HTTP API uses `include_metadata=true`. Raw packets and radio metadata remain excluded.

For soil probe depths, add `include_depth=True` to the same call. This adds `depth_cm`, the
installed probe depth at the time of each reading. Readings without a probe get null. The HTTP
API uses `include_depth=true`.

Run the setup cell to list approved measurements. Select measurements and an inclusive
`start` and exclusive `stop`, with timezone-aware timestamps and a window of at most 31 days.
Leave `sensor_aliases` empty for all public sensors, or select aliases from returned readings.
The client follows pagination with fixed time boundaries. It loads the selected window into
memory before writing. Use shorter windows for large datasets.

Set `export_formats` to CSV, JSON, Excel, or a tuple containing several formats.
The default is CSV. Each run uses a new output directory and preserves existing exports.
Excel stores timestamps as text to preserve timezone and source precision.
Dependencies: `pandas` and optional `openpyxl` for Excel.

Raw queries and raw exports require a personal token in the separate authenticated notebook.
An API error or rate limit stops this run. Retry later or reduce the selected window.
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
    root for root in candidate_roots if (root / "sensors/influxdb/public_client.py").is_file()
)
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))
from sensors.influxdb.public_client import (  # noqa: E402
    load_public_readings,
    public_measurements,
)

display(public_measurements())
measurements = ("temperature", "humidity", "co2")
sensor_aliases = ()  # Optional aliases such as sensor- followed by its displayed code.
stop = datetime.now(timezone.utc)
start = stop - timedelta(days=1)
export_formats = ("csv",)  # Also supported: json and xlsx.
""",
            ),
            (
                "code",
                """
frame = load_public_readings(
    measurements, start=start.isoformat(), stop=stop.isoformat(), sensors=sensor_aliases
)
display(frame.head(200))
output_root = Path(
    os.environ.get("IHV_SENSOR_EXPORT_DIR", str(repo_root / "tmp/sensor-exports"))
)
destination = output_root / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
if not export_formats or set(export_formats) - {"csv", "json", "xlsx"}:
    raise ValueError("Select csv, json, or xlsx output formats.")
destination.mkdir(parents=True, exist_ok=False)
paths = []
for output_format in export_formats:
    path = destination / f"sensor-data.{output_format}"
    if output_format == "csv":
        frame.to_csv(path, index=False)
    elif output_format == "json":
        frame.to_json(path, orient="records", date_format="iso", date_unit="ns")
    else:
        text_frame = frame.assign(time=frame["time"].map(lambda value: value.isoformat()))
        text_frame.to_excel(path, index=False)
    paths.append(str(path))
display({"observations": len(frame), "paths": paths})
""",
            ),
        ],
    )


def render_private_export_notebook() -> dict[str, object]:
    """Render authenticated export instructions, selection cells, and measurement discovery.

    Returns:
        Clean notebook format 4.5 JSON for CSV, JSON, and Excel exports with
        editable filters, stable cell IDs, and Python 3 kernel metadata.

    Require a personal credential and preserve the default one-day selection.
    The generator writes ``PRIVATE_EXPORT_FILENAME`` with no execution history.
    """
    return render_cells(
        PRIVATE_EXPORT_FILENAME,
        sensor_export_setup_cells.cells()
        + sensor_export_execution_cells.cells()
        + sensor_export_reference_cells.cells(),
    )
