"""Archive independent batch failures through the existing Kubernetes and S3 owners."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

from common.config.environment import text_env
from common.values.time_helpers import utc_now_compact
from k8s.failure_logging.failure_log_upload import S3Uploader
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.failure_logging.k8s_failure_capture import capture_workload_bundle
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient


STATE_KEY = "prometheus_failure_captures"
ALERTS = frozenset({"IHVBatchJobFailed", "IHVBatchJobDisappeared"})
_NAME = re.compile(r"[a-z0-9](?:[-a-z0-9]{0,251}[a-z0-9])?")


def failure_target(alert: Mapping[str, Any]) -> tuple[str, str] | None:
    """Select an owned Splat batch failure without accepting arbitrary API targets."""
    labels = alert.get("labels", {})
    if not isinstance(labels, Mapping):
        return None
    name = labels.get("job_name", "")
    if (
        labels.get("namespace") != "ihv-cenic"
        or labels.get("alertname") not in ALERTS
        or labels.get("team") != "ihv"
        or not isinstance(name, str)
        or not name.startswith("video-splat-")
        or not _NAME.fullmatch(name)
    ):
        return None
    return "ihv-cenic", name


def archive_alert(alert: dict[str, Any]) -> dict[str, str]:
    """Persist alert evidence and native diagnostics, publishing a completion marker last.

    A missing Job remains an explicitly unknown outcome. Other API or upload failures
    propagate so the next bridge poll retries without recording a successful capture.
    """
    target = failure_target(alert)
    if target is None:
        raise ValueError("The alert is not an owned batch failure.")
    namespace, name = target
    settings = FailureLogUploadSettings.from_environment()
    settings.require_credentials()
    client = KubernetesServiceAccountClient.from_environment()
    prefix = settings.object_prefix("job", namespace, name, utc_now_compact())
    uploader = S3Uploader(
        settings.endpoint_url,
        settings.bucket,
        settings.access_key_id,
        settings.secret_access_key,
        settings.region,
    )
    with tempfile.TemporaryDirectory(prefix="ihv-batch-diagnostics-") as directory:
        root = Path(directory)
        (root / "alert.json").write_text(json.dumps(alert, indent=2) + "\n")
        status = "resources_captured"
        try:
            capture_workload_bundle(
                client,
                root,
                namespace,
                resource_type="job",
                resource_name=name,
                tail_lines=2000,
            )
        except KubernetesApiError as error:
            if error.status_code != 404:
                raise
            status = "resource_missing_outcome_unknown"
        # Events are independent of log availability and explain scheduling and eviction.
        pods_file = root / "pods.json"
        pods = json.loads(pods_file.read_text()).get("items", []) if pods_file.exists() else []
        identities = [name, *(p["metadata"]["name"] for p in pods)]
        for index, identity in enumerate(identities):
            events = client.request(
                f"/api/v1/namespaces/{namespace}/events",
                query={"fieldSelector": "involvedObject.name=" + identity},
            )
            (root / f"events-{index}.json").write_text(json.dumps(events) + "\n")
        receipt = {"s3_prefix": f"s3://{settings.bucket}/{prefix}/", "status": status}
        uploader.upload_directory(root, prefix)
        complete = root / "capture-complete.json"
        complete.write_text(json.dumps(receipt) + "\n")
        uploader.upload_file(complete, prefix + "/capture-complete.json")
        return receipt


def capture_job_failure_alerts(
    alerts: Mapping[tuple[str, str], dict[str, Any]], state: dict[str, Any]
) -> tuple[bool, bool]:
    """Capture up to two failures per poll, independently of email transition deduplication.

    Returns state-change and capture-failure flags. A failed capture does not suppress its
    notification. Captures retry on later polls even when notification already succeeded.
    """
    if text_env("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES") != "1":
        return False, False
    previous = state.get(STATE_KEY, {})
    previous = previous if isinstance(previous, dict) else {}
    retained: dict[str, Any] = {}
    changed = False
    failed = False
    attempts = 0
    for identity, alert in alerts.items():
        target = failure_target(alert)
        if target is None:
            continue
        key = json.dumps([*identity, alert.get("activeAt", "")])
        if key in previous:
            retained[key] = previous[key]
        elif attempts < 2:
            attempts += 1
            try:
                with tempfile.TemporaryDirectory(prefix="ihv-alert-capture-") as directory:
                    path = Path(directory) / "alert.json"
                    path.write_text(json.dumps(alert))
                    completed = subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "k8s.monitoring.prometheus_failure_capture",
                            "--alert-file",
                            str(path),
                        ],
                        check=True,
                        capture_output=True,
                        text=True,
                        timeout=45,
                    )
                    retained[key] = json.loads(completed.stdout)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                failed = True
                print(
                    f"Batch diagnostic capture failed for {target[0]}/{target[1]}: "
                    f"{type(error).__name__}",
                    file=sys.stderr,
                )
        if key in retained:
            alert["diagnostic_capture"] = retained[key]
    if retained != previous:
        state[STATE_KEY] = retained
        changed = True
    return changed, failed


def main() -> int:
    """Run one bounded helper capture without sending application notifications."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alert-file", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(archive_alert(json.loads(args.alert_file.read_text()))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
