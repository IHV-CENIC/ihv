"""Print what changed since the recheck at 22:45 UTC on December 21.

Run in a map-sensor-ingestion Pod: python3 - < since_last.py

1. Restart times of every container in our namespaces that restarted in the window.
2. Each ihv-failed-job-archive Job that failed in the window.
3. The node and phase history of the alert-email run that hit its deadline at 08:51.
"""

import calendar
import json
import time
import urllib.parse
import urllib.request

BASE = "http://prometheus-k8s-0.prometheus-operated.monitoring.svc:9090/api/v1/"
START = calendar.timegm((2026, 12, 21, 22, 45, 0))
END = int(time.time())
NS = 'namespace=~"ihv-cenic|nrp-thingsboard"'


def get(path, **params):
    """Return the result list of one Prometheus API call."""
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    return json.load(urllib.request.urlopen(url, timeout=90))["data"]["result"]


def stamp(t):
    """Format a Unix time as UTC month-day hour:minute."""
    return time.strftime("%m-%dT%H:%M", time.gmtime(float(t)))


print("== restarts since 12-21T22:45 UTC")
query = (
    f"max by (namespace, pod, container) (kube_pod_container_status_restarts_total{{{NS}}})"
)
for series in get("query_range", query=query, start=START, end=END, step=120):
    values = [(t, float(v)) for t, v in series["values"]]
    steps = [f"{stamp(t)}->{int(v)}" for (_, p), (t, v) in zip(values, values[1:]) if v > p]
    if steps:
        m = series["metric"]
        print(m["namespace"], m["pod"], m.get("container"), ", ".join(steps))

print("== failed archive Jobs since 12-21T22:45 UTC")
query = (
    'max by (job_name) (kube_job_status_failed{namespace="ihv-cenic",'
    'job_name=~"ihv-failed-job-archive-.*"})'
)
for series in get("query_range", query=query, start=START, end=END, step=300):
    if any(float(v) > 0 for _, v in series["values"]):
        first = next(t for t, v in series["values"] if float(v) > 0)
        print(series["metric"]["job_name"], "failed first seen", stamp(first))

print("== alert-email 29965485 Pod")
EMAIL = 'namespace="nrp-thingsboard",pod=~"ihv-prometheus-alert-email-29965485.*"'
EMAIL_START = calendar.timegm((2026, 12, 22, 8, 44, 0))


def email_history(query):
    """Return each series of a range query over the 30 minutes of the email run."""
    return get("query_range", query=query, start=EMAIL_START, end=EMAIL_START + 1800, step=30)


def span(series):
    """Return the first and last time a series was seen."""
    return stamp(series["values"][0][0]), "to", stamp(series["values"][-1][0])


for series in email_history(f"kube_pod_info{{{EMAIL}}}"):
    m = series["metric"]
    print(m["pod"], "node", m.get("node"), "seen", *span(series))
for series in email_history(f"max by (pod, phase) (kube_pod_status_phase{{{EMAIL}}}) > 0"):
    m = series["metric"]
    print(m["pod"], m["phase"], *span(series))
query = (
    "max by (pod, container, reason) "
    f"(kube_pod_container_status_waiting_reason{{{EMAIL}}}) > 0"
)
for series in email_history(query):
    m = series["metric"]
    print("waiting", m.get("container"), m.get("reason"), *span(series))
