"""Build a quiet probe Job for the alert digest on a new failure runtime image.

The probe uses the digest CronJob's Job template with these changes:

- The init container uses the new runtime image.
- The SMTP and Slack Secrets are not mounted, notifications are off, and both webhook URLs are
  blank. The probe cannot send a message.
- The state backend is a file inside the Pod, so the production digest state is not touched.
- The default service account is used without a token, because file state needs no API access.

The command renders the digest for the 24 hours before the latest slot and prints it. Then it
runs the normal digest run, which reads Prometheus and records its window in the Pod's file.

Usage: build_probe.py <runtime image with digest> <job name>
"""

import copy
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[4]
MANIFEST = ROOT / "k8s/monitoring/prometheus-alert-digest.yaml"

SNIPPET = """
from datetime import UTC, datetime, timedelta
from k8s.monitoring import prometheus_alert_digest as d
from k8s.monitoring import prometheus_alert_history as h
from k8s.monitoring.prometheus_alert_scope import AlertScope

now = datetime.now(UTC)
end = d.slot_time(now)
window = d.DigestWindow(start=end - timedelta(hours=24), end=end, capped=True)
scope = AlertScope.from_environment()
scope.require_namespaces()
selector = d.digest_query(scope)
history = h.fetch_alert_history(
    f"max_over_time({selector}[{d.STEP_SECONDS}s])",
    start=int(window.start.timestamp()) + d.STEP_SECONDS,
    end=int(window.end.timestamp()),
    step_seconds=d.STEP_SECONDS,
    scope=scope,
)
rows = d.summarize_history(history, window=window, summaries=d._rule_summaries(scope))
title, text = d.render_digest(rows, window=window, critical_now=d._critical_now(scope, now))
print("PROBE-RENDER-BEGIN")
print(title)
print(text)
print("PROBE-RENDER-END", len(rows), "rows")
print("PROBE-RUN rc", d.run_digest())
"""


def main() -> int:
    image, name = sys.argv[1], sys.argv[2]
    if "@sha256:" not in image:
        raise SystemExit("The runtime image must carry a digest.")
    docs = [doc for doc in yaml.safe_load_all(MANIFEST.read_text()) if doc]
    cronjob = next(doc for doc in docs if doc["kind"] == "CronJob")
    spec = copy.deepcopy(cronjob["spec"]["jobTemplate"]["spec"])
    pod = spec["template"]["spec"]
    pod.pop("serviceAccountName", None)
    pod["automountServiceAccountToken"] = False
    init = next(c for c in pod["initContainers"] if c["name"] == "install-runtime-scripts")
    init["image"] = image
    container = next(c for c in pod["containers"] if c["name"] == "alert-digest")
    container.pop("envFrom", None)
    container["command"] = [
        "python3",
        "/app/scripts/failure-logging.pyz",
        "--",
        "python3",
        "-c",
        SNIPPET,
    ]
    overrides = {
        "FAILURE_ALERT_STATE_BACKEND": "file",
        "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0",
        "SLACK_WEBHOOK_URL": "",
        "FAILURE_ALERT_WEBHOOK_URL": "",
        "PROMETHEUS_ALERT_DIGEST_STATE_OWNER": name,
    }
    env = [item for item in container["env"] if item["name"] not in overrides]
    env += [{"name": key, "value": value} for key, value in overrides.items()]
    container["env"] = env
    spec["template"]["metadata"].setdefault("labels", {})["ihv-probe"] = "alert-digest"
    job = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": cronjob["metadata"]["namespace"],
            "labels": {"ihv-probe": "alert-digest"},
        },
        "spec": spec,
    }
    print(yaml.safe_dump(job, sort_keys=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
