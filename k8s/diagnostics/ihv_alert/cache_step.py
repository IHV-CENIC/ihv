import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

q = (
    'max by (__name__) ({namespace="nrp-thingsboard",pod="thingsboard-timescaledb-0",conta'
    'iner="postgres",image!="",__name__=~"container_memory_(usage_bytes|working_set_bytes|'
    'total_inactive_file_bytes|total_active_file_bytes)"})'
)
with urlopen(
    "https://prometheus.nrp-nautilus.io/api/v1/query_range?"
    + urlencode(
        dict(query=q, start="2026-09-09T08:30:00Z", end="2026-09-09T10:00:00Z", step=900)
    ),
    timeout=20,
) as r:
    print(json.dumps(json.load(r)["data"]["result"]))
counts: defaultdict[tuple[str, str], int] = defaultdict(int)
for log_record in Path("tmp/ihv-alert-20260909/bridge.log").read_text().splitlines():
    m = re.search(r"forward\s+(.+?)\s+(\d+) points", log_record)
    if m:
        counts[(log_record[:13], m[1])] += int(m[2])
for k, v in sorted(counts.items()):
    print(*k, v)
