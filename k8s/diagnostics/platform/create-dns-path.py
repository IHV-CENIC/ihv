import json
import subprocess
from pathlib import Path

p = Path("tmp/platform-20260910")
endpoints = ["10.96.0.10"] + sorted(
    {
        r["metric"]["instance"].split(":")[0]
        for r in json.loads((p / "dns-endpoints.json").read_text())["data"]["result"]
    }
)
code = (
    (p / "dns-path-probe.py")
    .read_text()
    .replace("ENDPOINTS = []", "ENDPOINTS = " + repr(endpoints))
)
for label, node in [
    ("path-starlight", "starlightdtn108.scidmz.northwestern.edu"),
    ("path-control", "nrp-c15.nysernet.org"),
]:
    d = json.loads((p / "ihv-platform-dns-starlight-20260910.json").read_text())
    d["metadata"]["name"] = "ihv-platform-" + label + "-20260910"
    s = d["spec"]["template"]["spec"]
    s["nodeSelector"]["kubernetes.io/hostname"] = node
    s["containers"][0]["command"] = ["python3", "-c", code]
    f = p / (d["metadata"]["name"] + ".json")
    f.write_text(json.dumps(d))
    subprocess.run(["kubectl", "create", "-f", str(f)], check=True)
