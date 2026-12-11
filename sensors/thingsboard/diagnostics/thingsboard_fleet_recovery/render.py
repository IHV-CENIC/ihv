import json
import re
import sys
import yaml
from pathlib import Path

root = Path("tmp/thingsboard-fleet-recovery")
d = yaml.safe_load(
    Path("sensors/reconciliation/k8s/sensor-store-reconciliation.job.yaml").read_text()
)
name = sys.argv[1]
action = sys.argv[2]
d["metadata"]["name"] = name
c = d["spec"]["template"]["spec"]["containers"][0]
image_match = re.search(
    r"export SENSOR_STORE_RECONCILIATION_IMAGE=(\S+)", (root / "image-build.log").read_text()
)
if image_match is None:
    raise ValueError("Required pattern was not found in retained input")
c["image"] = image_match.group(1)
for e in c["env"]:
    if e["name"] == "RECONCILIATION_ACTION":
        e["value"] = action
    if e["name"] in ["RECONCILIATION_DEVICES", "RECONCILIATION_PAYLOAD_KEYS"]:
        e["value"] = ""
window = json.loads((root / "window.json").read_text())
c["env"] += [
    {"name": "RECONCILIATION_START", "value": window["start"]},
    {"name": "RECONCILIATION_END", "value": window["end"]},
]
for v in d["spec"]["template"]["spec"]["volumes"]:
    if v["name"] == "thingsboard-api":
        v["secret"]["secretName"] = "ihv-fleet-recovery-api"
(root / (name + ".json")).write_text(json.dumps(d, indent=2))
