from pathlib import Path
from datetime import datetime, timezone
import json
import os
import hashlib
import nbformat
from nbclient import NotebookClient
from traitlets.config import Config
import pandas as pd
from openpyxl import load_workbook

home = Path.home()
source = home / "sensor-data-export.ipynb"
started = datetime.now(timezone.utc).isoformat()
proof = (
    home
    / "sensor-exports"
    / ("verification-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
)
proof.mkdir(parents=True, exist_ok=False)
nb = nbformat.read(source, as_version=4)
try:
    NotebookClient(
        nb,
        config=Config({"KernelManager": {"transport": "ipc"}}),
        timeout=300,
        kernel_name="python3",
        resources={"metadata": {"path": str(home)}},
    ).execute()
finally:
    nbformat.write(nb, proof / "executed-sensor-export.ipynb")
for cell in nb.cells:
    for output in cell.get("outputs", []):
        if output.output_type == "stream":
            print(output.text)
        if output.output_type == "error":
            raise RuntimeError(output)
exports = max(
    (p for p in (home / "sensor-exports").glob("*/sensor-data.csv")),
    key=lambda p: p.stat().st_mtime,
).parent
csv = pd.read_csv(exports / "sensor-data.csv")
records = json.loads((exports / "sensor-data.json").read_text())
book = load_workbook(exports / "sensor-data.xlsx", read_only=True, data_only=False)
sheet = book.worksheets[0]
assert len(csv) > 0
assert len(csv) == len(records) == sheet.max_row - 1
assert sheet.max_column == 6
summary = {
    "started": started,
    "finished": datetime.now(timezone.utc).isoformat(),
    "hostname": os.environ.get("HOSTNAME"),
    "notebook": str(source),
    "notebook_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "rows": len(csv),
    "columns": list(csv.columns),
    "exports": str(exports),
    "executed_notebook": str(proof / "executed-sensor-export.ipynb"),
    "errors": [],
}
(proof / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary, indent=2))
