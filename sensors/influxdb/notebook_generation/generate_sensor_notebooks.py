"""Regenerate the audited public InfluxDB sensor notebook suite.

This command owns suite definitions, output names, and ordered file writes.
The exploration, export, and analysis owners render their own workflows.
Module and filename invocation use the same generator, including rejection of
unexpected notebook files.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from sensors.influxdb.notebook_generation import sensor_notebook_documents as documents
    from sensors.influxdb.notebook_generation.sensor_csv_analysis_notebook import (
        ANALYSIS_FILENAME,
        render_analysis_notebook,
    )
    from sensors.influxdb.notebook_generation.sensor_export_notebook import (
        EXPORT_FILENAME,
        PRIVATE_EXPORT_FILENAME,
        render_export_notebook,
        render_private_export_notebook,
    )
else:
    import sensor_notebook_documents as documents
    from sensor_csv_analysis_notebook import ANALYSIS_FILENAME, render_analysis_notebook
    from sensor_export_notebook import (
        EXPORT_FILENAME,
        PRIVATE_EXPORT_FILENAME,
        render_export_notebook,
        render_private_export_notebook,
    )


NOTEBOOK_DIR = Path(__file__).resolve().parents[3] / "notebooks/sensor-notebooks"


DEFINITIONS = (
    documents.NotebookDefinition(
        "influx-EM500-CO2-915M-1.ipynb",
        "EM500 CO2 sensor 1",
        "Inspect one week of CO2, humidity, pressure, and temperature data.",
        'sources.sensor_notebook_spec("em500", "EM500-CO2-915M-1")',
    ),
    documents.NotebookDefinition(
        "influx-EM500-CO2-915M-2.ipynb",
        "EM500 CO2 sensor 2",
        "Inspect one week of CO2, humidity, pressure, and temperature data.",
        'sources.sensor_notebook_spec("em500", "EM500-CO2-915M-2")',
    ),
    documents.NotebookDefinition(
        "influx-EM500-CO2-915M-3.ipynb",
        "EM500 CO2 sensor 3",
        "Inspect one week of CO2, humidity, pressure, and temperature data.",
        'sources.sensor_notebook_spec("em500", "EM500-CO2-915M-3")',
    ),
    documents.NotebookDefinition(
        "influx-EM500-CO2-915M-4.ipynb",
        "EM500 CO2 sensor 4",
        "Inspect one week of CO2, humidity, pressure, and temperature data.",
        'sources.sensor_notebook_spec("em500", "EM500-CO2-915M-4")',
    ),
    documents.NotebookDefinition(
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
    documents.NotebookDefinition(
        "influx-SDI-12-LS-ATMOS-41.ipynb",
        "ATMOS 41 weather station",
        "Decode and inspect one week of raw ATMOS 41 Gen2 observations from block I.",
        'sources.sensor_notebook_spec("atmos41")',
        expand_atmos41=True,
    ),
    documents.NotebookDefinition(
        "influx-SE01-LS-1.ipynb",
        "SE01 soil sensor 1",
        "Inspect one week of soil conductivity, temperature, and water content.",
        'sources.sensor_notebook_spec("se01", "SE01-LS-1")',
    ),
    documents.NotebookDefinition(
        "influx-SE01-LS-2.ipynb",
        "SE01 soil sensor 2",
        "Inspect one week of soil conductivity, temperature, and water content.",
        'sources.sensor_notebook_spec("se01", "SE01-LS-2")',
    ),
    documents.NotebookDefinition(
        "influx-SE01-LS-3.ipynb",
        "SE01 soil sensor 3",
        "Inspect one week of soil conductivity, temperature, and water content.",
        'sources.sensor_notebook_spec("se01", "SE01-LS-3")',
    ),
    documents.NotebookDefinition(
        "influx-SE01-LS-4.ipynb",
        "SE01 soil sensor 4",
        "Inspect one week of soil conductivity, temperature, and water content.",
        'sources.sensor_notebook_spec("se01", "SE01-LS-4")',
    ),
    documents.NotebookDefinition(
        "influx-SE0X-LS.ipynb",
        "SE0X four-probe soil sensor",
        "Inspect one week of conductivity, temperature, and water content "
        "for all four probes.",
        'sources.sensor_notebook_spec("se0x", "SE0X-LS-1")',
    ),
    documents.NotebookDefinition(
        "influx-SenseCAP-S2103-CO2-1.ipynb",
        "SenseCAP S2103 CO2 sensor 1",
        "Inspect one week of temperature, humidity, and CO2 data.",
        'sources.sensor_notebook_spec("sensecap", "SenseCAP-S2103-CO2-1")',
    ),
    documents.NotebookDefinition(
        "influx-SenseCAP-S2103-CO2-2.ipynb",
        "SenseCAP S2103 CO2 sensor 2",
        "Inspect one week of temperature, humidity, and CO2 data.",
        'sources.sensor_notebook_spec("sensecap", "SenseCAP-S2103-CO2-2")',
    ),
)


def main() -> int:
    """Write the audited sensor and export notebooks after checking the output directory.

    Returns:
        Zero after writing every notebook as indented UTF-8 JSON with a final newline.

    Raises:
        RuntimeError: If the directory contains an unexpected notebook filename.
        OSError: If directory creation or a notebook write fails.

    Create the output directory before checking filenames. Reject unexpected
    notebooks before writing any documents. A later write failure keeps earlier writes.
    """
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    expected_names = {definition.filename for definition in DEFINITIONS} | {
        EXPORT_FILENAME,
        PRIVATE_EXPORT_FILENAME,
        ANALYSIS_FILENAME,
    }
    existing_names = {path.name for path in NOTEBOOK_DIR.glob("*.ipynb")}
    unexpected = existing_names - expected_names
    if unexpected:
        names = ", ".join(sorted(unexpected))
        raise RuntimeError(f"Refusing to ignore unexpected sensor notebooks: {names}")

    for definition in DEFINITIONS:
        destination = NOTEBOOK_DIR / definition.filename
        document = documents.render_notebook(definition)
        destination.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    (NOTEBOOK_DIR / EXPORT_FILENAME).write_text(
        json.dumps(render_export_notebook(), indent=1) + "\n", encoding="utf-8"
    )
    (NOTEBOOK_DIR / PRIVATE_EXPORT_FILENAME).write_text(
        json.dumps(render_private_export_notebook(), indent=1) + "\n", encoding="utf-8"
    )
    (NOTEBOOK_DIR / ANALYSIS_FILENAME).write_text(
        json.dumps(render_analysis_notebook(), indent=1) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
