from typing import Any
import json
from pathlib import Path

notebook = json.loads(
    Path("notebooks/sensor-notebooks/influx-sensor-export.ipynb").read_text()
)
state: dict[str, Any] = {"display": lambda value: print(value.head(3).to_string(index=False))}
for index, cell in enumerate(notebook["cells"]):
    if cell["cell_type"] == "code":
        print(f"Executing cell {index}", flush=True)
        exec(compile("".join(cell["source"]), f"notebook-cell-{index}", "exec"), state)
frame = state["frame"]
assert not frame.empty, "Live notebook returned no observations"
paths = list(state["output_dir"].iterdir())
assert {path.suffix for path in paths} == {".csv", ".json", ".xlsx"}
print(f"Live export PASS: {len(frame)} observations, {len(paths)} files", flush=True)
Path("tmp/task-sensor-export/live-summary.json").write_text(
    json.dumps({"rows": len(frame), "files": [str(p) for p in paths]})
)
