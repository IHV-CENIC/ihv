import json
import re
import sys
import yaml
from pathlib import Path

r = Path("tmp/thingsboard-fleet-recovery")
d = yaml.safe_load(
    Path("sensors/reconciliation/k8s/sensor-history-backfill.job.yaml").read_text()
)
d["metadata"]["name"] = sys.argv[1]
c = d["spec"]["template"]["spec"]["containers"][0]
image_match = re.search(
    r"export SENSOR_STORE_RECONCILIATION_IMAGE=(\S+)", (r / "image-build.log").read_text()
)
if image_match is None:
    raise ValueError("Required pattern was not found in retained input")
c["image"] = image_match.group(1)
w = json.loads((r / "window.json").read_text())
for e in c["env"]:
    if e["name"] == "BACKFILL_START":
        e["value"] = w["start"]
    if e["name"] == "BACKFILL_END":
        e["value"] = w["end"]
    if e["name"] == "RECONCILIATION_APPLY":
        e["value"] = sys.argv[2]
c["args"][0] = c["args"][0].replace(
    '--window-hours "$BACKFILL_WINDOW_HOURS"',
    '--refresh-existing --window-hours "$BACKFILL_WINDOW_HOURS"',
)
(r / (sys.argv[1] + ".json")).write_text(json.dumps(d, indent=2))
