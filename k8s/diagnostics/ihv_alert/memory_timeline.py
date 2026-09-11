from typing import Any
import datetime
import json
import time
from urllib.parse import urlencode
from urllib.request import urlopen

end = int(time.time())
start = end - 86400
sel = (
    '{namespace="nrp-thingsboard",pod="thingsboard-timescaledb-0",container="postgres",ima'
    'ge!=""}'
)
qs = {
    "working_GiB": "max(container_memory_working_set_bytes" + sel + ")/1073741824",
    "activefile_GiB": "max(container_memory_total_active_file_bytes" + sel + ")/1073741824",
    "rss_MiB": "max(container_memory_rss" + sel + ")/1048576",
    "cpu_cores": "sum(rate(container_cpu_usage_seconds_total" + sel + "[5m]))",
    "read_MiB_s": "sum(rate(container_fs_reads_bytes_total" + sel + "[5m]))/1048576",
    "write_MiB_s": "sum(rate(container_fs_writes_bytes_total" + sel + "[5m]))/1048576",
}
all_data = {}
for name, q in qs.items():
    with urlopen(
        "https://prometheus.nrp-nautilus.io/api/v1/query_range?"
        + urlencode(dict(query=q, start=start, end=end, step=300)),
        timeout=20,
    ) as r:
        d = json.load(r)["data"]["result"]
    all_data[name] = d
Path = None
with open("tmp/ihv-alert-20260909/memory-timeline.json", "w") as f:
    json.dump(all_data, f)
print("UTC", " ".join(qs))
rows: dict[float, dict[str, Any]] = {}
for name, rs in all_data.items():
    for rsingle in rs:
        for t, v in rsingle["values"]:
            rows.setdefault(t, {})[name] = float(v)
prev = None
for i, (t, vals) in enumerate(sorted(rows.items())):
    current = vals.get("working_GiB", 0)
    if i % 12 == 0 or (prev is not None and abs(current - prev) > 0.15):
        print(
            datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat(),
            " ".join(f"{vals.get(k, 0):.3f}" for k in qs),
        )
    prev = current
