import collections
import json
from datetime import datetime, timezone
from pathlib import Path

now = datetime.now(timezone.utc)
for path in ["/tmp/ihv-nrp-audit.json", "/tmp/ihv-cenic-audit.json"]:
    try:
        items = json.loads(Path(path).read_text())["items"]
    except ValueError:
        continue
    uids = {x["metadata"]["uid"] for x in items}
    print("\n", path, dict(collections.Counter(x["kind"] for x in items)))
    for x in items:
        k = x["kind"]
        m = x["metadata"]
        s = x.get("status", {})
        spec = x.get("spec", {})
        age = (
            now - datetime.fromisoformat(m["creationTimestamp"].replace("Z", "+00:00"))
        ).total_seconds() / 86400
        owners = (
            ",".join(o["kind"] + "/" + o["name"] for o in m.get("ownerReferences", [])) or "-"
        )
        conditions = ",".join(
            c["type"] + ":" + c.get("reason", "")
            for c in s.get("conditions", [])
            if c.get("status") == "True"
        )
        if k == "ReplicaSet":
            continue
        if (
            k == "Job"
            and (age > 2 or spec.get("suspend") or s.get("active"))
            or k in ["Deployment", "StatefulSet", "CronJob"]
            and (spec.get("replicas", 1) == 0 or spec.get("suspend"))
            or k == "Pod"
            and (
                not m.get("ownerReferences")
                or m.get("deletionTimestamp")
                or s.get("phase") not in ["Running", "Succeeded"]
            )
        ):
            print(
                k,
                m["name"],
                f"{age:.1f}d",
                "owner=" + owners,
                "phase=" + str(s.get("phase", "")),
                "replicas=" + str(spec.get("replicas", "")),
                "active=" + str(s.get("active", "")),
                "suspended=" + str(spec.get("suspend", "")),
                "deleting=" + str(m.get("deletionTimestamp", "")),
                conditions,
            )
