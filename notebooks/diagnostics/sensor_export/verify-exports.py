import json
from pathlib import Path
import pandas as pd
from openpyxl import load_workbook

summary = json.loads(Path("tmp/task-sensor-export/live-summary.json").read_text())
paths = {Path(p).suffix: Path(p) for p in summary["files"]}
rows = json.loads(paths[".json"].read_text())
assert len(rows) == summary["rows"]
assert len(pd.read_csv(paths[".csv"])) == summary["rows"]
book = load_workbook(paths[".xlsx"], read_only=True, data_only=False)
assert book["sensor_data"].max_row == summary["rows"] + 1
assert book["sensor_data"].max_column == 6
book.close()
print("Live CSV, JSON, and Excel row counts and workbook dimensions: PASS")
