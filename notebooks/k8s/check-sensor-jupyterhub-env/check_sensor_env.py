#!/usr/bin/env python3
# Check the Sensor Data notebook image: its package versions, the home step of its start
# script, and a run of the export and analysis notebooks. The Pod in pod.yaml runs this file.
import json
import os
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

# The check edits these lines of the packaged notebooks, as a user does.
EXPORT_FORMATS = 'export_formats = ("csv",)'
SEASON = ('start="2026-01-01T00:00:00-08:00"', 'stop="2026-09-01T00:00:00-07:00"')


def require(condition, message):
    """Stop the check with a message when a condition is false."""
    if not condition:
        raise SystemExit(message)


expected_versions = {
    "influxdb-client": "1.50.0",
    "openpyxl": "3.1.5",
    "pandas": "3.1.2",
    "polars": "2.2.0",
}
for distribution, expected in expected_versions.items():
    actual = version(distribution)
    print(f"{distribution}: {actual}")
    require(actual == expected, f"{distribution}: expected {expected}, found {actual}")
subprocess.run([sys.executable, "-m", "pip", "check"], check=True)

repo = os.environ["NOTEBOOK_REPO_ROOT"]
sys.path.insert(0, repo)
import nbclient
import nbformat
import pandas as pd
from openpyxl import load_workbook
import sensors.influxdb.public_client
import sensors.influxdb.sensor_csv_analysis_cache
import sensors.influxdb.sensor_export

print("jupyterhub-singleuser:", shutil.which("jupyterhub-singleuser"))
require(shutil.which("jupyterhub-singleuser"), "missing jupyterhub-singleuser")
start = Path("/usr/local/bin/start-ihv-sensor-notebook")
require(os.access(start, os.X_OK), f"missing start script: {start}")

# The start script runs this step before the server starts.
home = Path.home()
subprocess.run(
    [sys.executable, "-m", "sensors.influxdb.sensor_notebook_home"],
    env={**os.environ, "PYTHONPATH": repo},
    check=True,
)
print("home:", sorted(p.name for p in home.iterdir() if not p.name.startswith(".")))


def execute(name, edits):
    """Run a notebook of the home after the edits, and stop on an error output."""
    notebook = nbformat.read(home / name, as_version=4)
    for old, new in edits:
        cells = [c for c in notebook.cells if c.cell_type == "code" and old in c.source]
        require(len(cells) == 1 and cells[0].source.count(old) == 1, f"{name}: {old}")
        cells[0].source = cells[0].source.replace(old, new)
    client = nbclient.NotebookClient(
        notebook,
        timeout=600,
        kernel_name="python3",
        resources={"metadata": {"path": str(home)}},
    )
    client.execute()
    errors = [
        output
        for cell in notebook.cells
        if cell.cell_type == "code"
        for output in cell.get("outputs", [])
        if output.get("output_type") == "error"
    ]
    require(not errors, f"{name}: {errors}")
    print(f"{name}: ran with no error output", flush=True)


execute(
    "sensor-data-export.ipynb",
    [(EXPORT_FORMATS, 'export_formats = ("csv", "json", "xlsx")')],
)
runs = [p for p in Path(os.environ["IHV_SENSOR_EXPORT_DIR"]).iterdir() if p.is_dir()]
require(len(runs) == 1, f"export folders: {runs}")
paths = {p.suffix: p for p in runs[0].iterdir()}
require(set(paths) == {".csv", ".json", ".xlsx"}, f"export files: {sorted(paths)}")
frame = pd.read_csv(paths[".csv"])
rows = len(frame)
require(rows > 0, "the export has no rows")
columns = {"time", "sensor", "measurement", "value"}
require(set(frame.columns) == columns, f"columns: {list(frame.columns)}")
require(len(json.loads(paths[".json"].read_text())) == rows, "JSON rows differ")
sheet = load_workbook(paths[".xlsx"], read_only=True).worksheets[0]
require((sheet.max_row, sheet.max_column) == (rows + 1, 4), "Excel rows differ")
print(f"export: {rows} rows in CSV, JSON, and Excel", flush=True)

# The season of the analysis covers the day of the export.
os.environ["IHV_SENSOR_CSV"] = str(paths[".csv"])
os.environ["IHV_SENSOR_ANALYSIS_OUTPUT"] = str(home / "analysis-check")
times = pd.to_datetime(frame["time"], utc=True, format="ISO8601")
first = times.min().floor("D")
last = times.max().floor("D") + pd.Timedelta(days=1)
execute(
    "sensor-data-analysis.ipynb",
    [
        (SEASON[0], f'start="{first.isoformat()}"'),
        (SEASON[1], f'stop="{last.isoformat()}"'),
    ],
)
manifests = list((home / "analysis-check").glob("sensor-data-analysis/*/manifest.json"))
require(len(manifests) == 1, f"analysis manifests: {manifests}")
print("analysis manifest:", sorted(json.loads(manifests[0].read_text())))
print("sensor check PASS", flush=True)
