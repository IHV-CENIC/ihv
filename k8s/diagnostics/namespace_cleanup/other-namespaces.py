from typing import Any
import json
from pathlib import Path
from kubernetes import client
from kubernetes.client.exceptions import ApiException

cfg = client.Configuration()
cfg.host = "http://127.0.0.1:18091"
client.Configuration.set_default(cfg)
c = client.CoreV1Api()
a = client.AppsV1Api()
b = client.BatchV1Api()
result: dict[str, dict[str, Any]] = {}
for ns in ["ihv-cenic-coder", "ihv-jupyterlab", "ihv-llm"]:
    result[ns] = {}
    for kind, fn in [
        ("Pod", c.list_namespaced_pod),
        ("Job", b.list_namespaced_job),
        ("CronJob", b.list_namespaced_cron_job),
        ("Deployment", a.list_namespaced_deployment),
        ("StatefulSet", a.list_namespaced_stateful_set),
        ("Service", c.list_namespaced_service),
        ("PersistentVolumeClaim", c.list_namespaced_persistent_volume_claim),
    ]:
        try:
            items = fn(ns).items
        except ApiException as e:
            result[ns][kind] = {"error": e.status}
            continue
        result[ns][kind] = [
            {
                "name": x.metadata.name,
                "created": str(x.metadata.creation_timestamp),
                "owners": [z.name for z in (x.metadata.owner_references or [])],
                "phase": getattr(x.status, "phase", None) if hasattr(x, "status") else None,
                "replicas": getattr(x.spec, "replicas", None),
                "ready": getattr(x.status, "ready_replicas", None)
                if hasattr(x, "status")
                else None,
                "suspend": getattr(x.spec, "suspend", None),
            }
            for x in items
        ]
print(json.dumps(result, indent=2))
Path("tmp/namespace-cleanup-20260910/other-namespaces.json").write_text(
    json.dumps(result, indent=2)
)
