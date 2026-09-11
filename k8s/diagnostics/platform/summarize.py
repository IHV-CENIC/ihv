import json
from pathlib import Path

p = Path("tmp/platform-20260910")
nodes = {x["metadata"]["name"]: x for x in json.loads((p / "nodes.json").read_text())["items"]}
bad = set()
for ns in ["nrp", "cenic"]:
    pods = {
        x["metadata"]["name"]: x
        for x in json.loads((p / f"{ns}-pods.json").read_text())["items"]
    }
    for e in json.loads((p / f"{ns}-events.json").read_text())["items"]:
        if e["type"] != "Warning":
            continue
        n = e["involvedObject"]["name"]
        host = e.get("source", {}).get("host") or pods.get(n, {}).get("spec", {}).get(
            "nodeName"
        )
        bad.add(host)
        print(ns, e.get("lastTimestamp"), n, host, e["reason"], e.get("message", "")[:650])
for n in sorted(bad - {None}):
    x = nodes.get(n, {})
    print(
        "NODE",
        n,
        "taints",
        x.get("spec", {}).get("taints"),
        "conditions",
        [
            (c["type"], c["status"], c.get("lastTransitionTime"), c.get("message"))
            for c in x.get("status", {}).get("conditions", [])
        ],
        "runtime",
        x.get("status", {}).get("nodeInfo", {}).get("containerRuntimeVersion"),
    )
