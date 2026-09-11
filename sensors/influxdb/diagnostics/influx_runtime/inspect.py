from pathlib import Path
import json

base = Path("tmp/task-influx-runtime")
for c in json.loads((base / "configmaps.json").read_text())["items"]:
    print(c["metadata"]["name"], [(k, len(v)) for k, v in c.get("data", {}).items()])
    for key, value in c.get("data", {}).items():
        out = base / "sources" / c["metadata"]["name"] / key
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(value)
for w in json.loads((base / "workloads.json").read_text())["items"]:
    print(w["kind"], w["metadata"]["name"])
    s = w["spec"]
    p = (
        s["template"]["spec"]
        if w["kind"] == "Deployment"
        else s["jobTemplate"]["spec"]["template"]["spec"]
    )
    for c in p["containers"]:
        print(" ", c["name"], c["image"], "command", c.get("command"), "args", c.get("args"))
        print(" mounts", c.get("volumeMounts"))
    print(" volumes", p.get("volumes"))
