import json
import time
import threading
import datetime
from pathlib import Path
from kubernetes import client, watch

cfg = client.Configuration()
cfg.host = "http://127.0.0.1:18092"
api = client.ApiClient(cfg)
b = client.BatchV1Api(api)
c = client.CoreV1Api(api)
end = time.monotonic() + 240
out = Path("tmp/platform-20260910/deeper/schedule-watch.jsonl")
lock = threading.Lock()
name = "ihv-chirpstack-archive-deadman"


def emit(row):
    with lock:
        with out.open("a") as f:
            f.write(
                json.dumps(
                    {
                        "observed": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        **row,
                    }
                )
                + "\n"
            )


def run(fn, kind, **kwargs):
    while time.monotonic() < end:
        try:
            for ev in watch.Watch().stream(
                fn, namespace="nrp-thingsboard", timeout_seconds=30, **kwargs
            ):
                o = ev["object"]
                m = o.metadata
                if not m.name.startswith(name):
                    continue
                s = o.status
                row = {
                    "kind": kind,
                    "event": ev["type"],
                    "name": m.name,
                    "uid": m.uid,
                    "rv": m.resource_version,
                    "created": str(m.creation_timestamp),
                    "status": api.sanitize_for_serialization(s),
                }
                if kind == "CronJob":
                    row["generation"] = m.generation
                    row["annotation_keys"] = list((m.annotations or {}).keys())
                    row["policy"] = o.spec.concurrency_policy
                emit(row)
                if time.monotonic() > end:
                    return
        except Exception as e:
            emit({"watch_error": kind, "error_type": type(e).__name__})


threads = [
    threading.Thread(
        target=run,
        args=(b.list_namespaced_cron_job, "CronJob"),
        kwargs={"field_selector": "metadata.name=" + name},
    ),
    threading.Thread(target=run, args=(b.list_namespaced_job, "Job")),
]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("Watch complete; records", sum(1 for _ in out.open()))
