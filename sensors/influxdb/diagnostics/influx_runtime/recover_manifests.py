from pathlib import Path
import json
import yaml

base = Path("tmp/task-influx-runtime")
dest = Path("dashboard/influxdb/runtime")
for w in json.loads((base / "workloads.json").read_text())["items"]:
    name = w["metadata"]["name"]
    s = w["spec"]
    p = (
        s["template"]["spec"]
        if w["kind"] == "Deployment"
        else s["jobTemplate"]["spec"]["template"]["spec"]
    )
    clean = {
        "apiVersion": w["apiVersion"],
        "kind": w["kind"],
        "metadata": {"name": name, "namespace": "nrp-thingsboard"},
        "spec": s,
    }
    p["volumes"] = [v for v in p.get("volumes", []) if v["name"] != "script"]
    for c in p["containers"]:
        c["volumeMounts"] = [v for v in c.get("volumeMounts", []) if v["name"] != "script"]
        c["image"] = (
            "__INFLUX_RESTORE_IMAGE__"
            if name == "influxdb-restore-drill"
            else "__INFLUX_RUNTIME_IMAGE__"
        )
        if name == "influxdb-timescaledb-bridge":
            c["command"] = ["python", "-m", "sensors.influxdb.runtime.bridge"]
            c.pop("args", None)
    if name == "influxdb-timescaledb-bridge":
        s["strategy"] = {"type": "Recreate"}
    if w["kind"] == "Deployment":
        s["template"]["metadata"].pop("creationTimestamp", None)
    else:
        s["jobTemplate"]["metadata"].pop("creationTimestamp", None)
        s["jobTemplate"]["spec"]["template"]["metadata"].pop("creationTimestamp", None)
    dest.joinpath(name + ".yaml").write_text(yaml.safe_dump(clean, sort_keys=False))
