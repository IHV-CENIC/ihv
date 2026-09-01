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
    cell_ids = [
        sha256(f"{definition.filename}:{index}".encode()).hexdigest()[:16]
        for index in range(3)
    ]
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
    return {
        "cells": [
            {
                "cell_type": "markdown",
                "id": cell_ids[0],
                "metadata": {},
                "source": _source_lines(markdown),
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "id": cell_ids[1],
                "metadata": {},
                "outputs": [],
                "source": _source_lines(setup),
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "id": cell_ids[2],
                "metadata": {},
                "outputs": [],
                "source": _source_lines(execution),
            },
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


def main() -> int:
    """Regenerate every checked-in sensor notebook deterministically."""
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    expected_names = {definition.filename for definition in DEFINITIONS}
    existing_names = {path.name for path in NOTEBOOK_DIR.glob("*.ipynb")}
    unexpected = existing_names - expected_names
    if unexpected:
        names = ", ".join(sorted(unexpected))
        raise RuntimeError(f"Refusing to ignore unexpected sensor notebooks: {names}")

    for definition in DEFINITIONS:
        destination = NOTEBOOK_DIR / definition.filename
        document = render_notebook(definition)
        destination.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
