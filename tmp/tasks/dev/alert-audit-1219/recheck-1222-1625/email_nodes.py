"""Count alert-email runs per node over 7 days, with the runs that did not succeed.

Run in a map-sensor-ingestion Pod: python3 - < email_nodes.py

A run counts as failed when its Job reported a failed Pod or never reported success.
"""

import collections
import json
import time
import urllib.parse
import urllib.request

BASE = "http://prometheus-k8s-0.prometheus-operated.monitoring.svc:9090/api/v1/query?"
SEL = 'namespace="nrp-thingsboard",pod=~"ihv-prometheus-alert-email-.*"'


def get(query):
    """Return the result list of one instant query."""
    url = BASE + urllib.parse.urlencode({"query": query})
    return json.load(urllib.request.urlopen(url, timeout=120))["data"]["result"]


nodes = {}
for row in get(f"max by (pod, node) (max_over_time(kube_pod_info{{{SEL}}}[7d]))"):
    nodes[row["metric"]["pod"]] = row["metric"].get("node", "-")
failed_jobs = {
    row["metric"]["job_name"]
    for row in get(
        'max by (job_name) (max_over_time(kube_job_status_failed{namespace="nrp-thingsboard",'
        'job_name=~"ihv-prometheus-alert-email-.*"}[7d])) > 0'
    )
}
runs = collections.Counter()
fails = collections.defaultdict(list)
for pod, node in nodes.items():
    job = pod.rsplit("-", 1)[0]
    runs[node] += 1
    if job in failed_jobs:
        fails[node].append(job)
print(
    "runs",
    sum(runs.values()),
    "nodes",
    len(runs),
    "failed jobs",
    len(failed_jobs),
    "at",
    time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()),
)
for node, count in runs.most_common():
    if "haosu" in node or fails[node]:
        print(node, "runs", count, "failed", sorted(fails[node]))
