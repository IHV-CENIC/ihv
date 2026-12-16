import copy
import re
from pathlib import Path
import yaml

base = Path("tmp/task-influx-runtime")
runtime = Path("sensors/influxdb/runtime")
commands = {
    "influxdb-timescaledb-bridge": (
        "import json,runpy; "
        "m=runpy.run_module('sensors.influxdb.runtime.bridge',run_name='preflight'); "
        "c=m['influx'](); targets=m['discover'](c); print(json.dumps({'targets':targets})); "
        "c.close(); p=m['pg'](); cur=p.cursor(); "
        "cur.execute('SELECT bucket,watermark,updated_at FROM telemetry.bridge_state "
        "ORDER BY bucket'); print(json.dumps(cur.fetchall(),default=str)); p.close()"
    ),
    "influxdb-metadata-snapshot": (
        "import runpy; "
        "m=runpy.run_module('sensors.influxdb.runtime.snapshot_metadata',"
        "run_name='preflight'); "
        "parts=m['fetch_metadata'](); m['verify_bolt'](parts.get('kv')); "
        "print('Metadata read and bolt verification passed')"
    ),
    "influxdb-watchdog": (
        "import runpy,sys; "
        "m=runpy.run_module('sensors.influxdb.runtime.watchdog',run_name='preflight'); "
        "[m[n]() for n in ('check_health','check_bolt','check_replication',"
        "'check_snapshots','check_ingest')]; "
        "print('Watchdog checks complete without reporting'); sys.exit(bool(m['problems']))"
    ),
}
for p in runtime.glob("influxdb-*.yaml"):
    is_restore = "restore-drill" in p.name
    log = base / ("restore-build-v2.log" if is_restore else "python-build-v3.log")
    text = log.read_text()
    image_match = re.search(r"export INFLUX_(?:RESTORE|RUNTIME)_IMAGE=(\S+)", text)
    if not image_match:
        continue
    s = re.sub(r"image: .*", "image: " + image_match[1], p.read_text())
    p.write_text(s)
    w = yaml.safe_load(s)
    name = w["metadata"]["name"]
    spec = copy.deepcopy(
        w["spec"]["jobTemplate"]["spec"]
        if w["kind"] == "CronJob"
        else {"template": w["spec"]["template"]}
    )
    spec["backoffLimit"] = 0
    spec["activeDeadlineSeconds"] = 600
    spec["ttlSecondsAfterFinished"] = 86400
    pod = spec["template"]["spec"]
    pod["restartPolicy"] = "Never"
    c = pod["containers"][0]
    if name in commands:
        c["command"] = ["python", "-c", commands[name]]
        c.pop("args", None)
    if name == "influxdb-standby-reconcile":
        c["env"].append({"name": "DRY_RUN", "value": "true"})
    for mount in c.get("volumeMounts", []):
        mount["readOnly"] = True
    job = "image-v2-check-" + name
    (base / (job + ".yaml")).write_text(
        yaml.safe_dump(
            {
                "apiVersion": "batch/v1",
                "kind": "Job",
                "metadata": {"name": job, "namespace": "nrp-thingsboard"},
                "spec": spec,
            }
        )
    )
