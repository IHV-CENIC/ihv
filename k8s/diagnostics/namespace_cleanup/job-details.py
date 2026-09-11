import collections
import json
from pathlib import Path

for p in ["/tmp/ihv-nrp-audit.json", "/tmp/ihv-cenic-audit.json"]:
    items = json.loads(Path(p).read_text())["items"]
    print("\n", p)
    jobs = [i for i in items if i["kind"] == "Job"]
    groups: collections.Counter[tuple[str, str, str, int | None]] = collections.Counter()
    for j in jobs:
        m = j["metadata"]
        s = j.get("status", {})
        spec = j["spec"]
        prefix = (
            "dagster-step"
            if m["name"].startswith("dagster-step-")
            else m["name"].rsplit("-", 1)[0]
        )
        owner = ",".join(o["kind"] for o in m.get("ownerReferences", [])) or "-"
        condition = ",".join(
            c["type"] for c in s.get("conditions", []) if c.get("status") == "True"
        )
        groups[(prefix, owner, condition, spec.get("ttlSecondsAfterFinished"))] += 1
    print("job groups", groups)
    for j in (
        jobs[:2] + [j for j in jobs if j["metadata"]["name"].startswith("dagster-step")][:2]
    ):
        print(
            "sample",
            j["metadata"]["name"],
            j["metadata"].get("labels"),
            j["metadata"].get("ownerReferences"),
            j["status"],
            {
                k: j["spec"].get(k)
                for k in ["ttlSecondsAfterFinished", "activeDeadlineSeconds", "backoffLimit"]
            },
        )
    rs = [i for i in items if i["kind"] == "ReplicaSet"]
    print(
        "replicaset counters",
        collections.Counter(
            (i["spec"].get("replicas", 0), bool(i["metadata"].get("ownerReferences")))
            for i in rs
        ),
    )
