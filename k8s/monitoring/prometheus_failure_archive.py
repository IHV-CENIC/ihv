"""Archive one owned batch failure in a bounded child process of the capture queue.

The queue in :mod:`k8s.monitoring.prometheus_failure_capture` runs this module with
``python -m`` and a 45-second deadline. The child prints its receipt as JSON on stdout. On
stderr it reports its current stage and its archive-scan cursor with the prefixes below, so
the parent can name a timed-out stage and resume the scan. A failure ends with one JSON error
line on stderr.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import tempfile
from typing import Any
import urllib.error

from common.values.time_helpers import parse_aware_rfc3339_utc, utc_now_compact
from k8s.failure_logging.failure_log_upload import S3Uploader
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.failure_logging.k8s_failure_capture import capture_workload_bundle
from k8s.monitoring.prometheus_alert_contract import (
    alert_resource_name,
    terminal_job_reference,
)
from k8s.monitoring.prometheus_failure_targets import (
    CONTROLLER_EVENT_ALERT,
    UID_PATTERN,
    controller_event_alert,
    failure_target,
)
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient


CAPTURE_STAGE_PREFIX = "Capture stage: "
ARCHIVE_CURSOR_PREFIX = "Capture archive cursor: "
CAPTURE_STAGES = frozenset(
    {
        "archive_lookup",
        "workload_read",
        "event_read",
        "artifact_upload",
        "completion_upload",
    }
)


def _report_stage(stage: str) -> None:
    """Flush the current operation so the parent can identify a timed-out stage."""
    print(f"{CAPTURE_STAGE_PREFIX}{stage}", file=sys.stderr, flush=True)


def _archived_object(store: S3Uploader, key: str, maximum: int) -> dict[str, Any]:
    """Read archive JSON, leaving transport errors eligible for a retry."""
    payload = store.read_object(key, maximum=maximum)
    try:
        value = json.loads(payload) if payload is not None else None
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _capture_folder(prefix: str, folder: str) -> bool:
    return (
        folder.startswith(prefix)
        and re.fullmatch(r"[0-9]{8}T[0-9]{6}Z/", folder.removeprefix(prefix)) is not None
    )


def _matches_archived_job(job: dict[str, Any], identity: tuple[str, str, str]) -> bool:
    metadata, status = job.get("metadata"), job.get("status")
    if not isinstance(metadata, dict) or not isinstance(status, dict):
        return False
    conditions = status.get("conditions")
    return (
        (metadata.get("namespace"), metadata.get("name"), metadata.get("uid")) == identity
        and isinstance(conditions, list)
        and any(
            isinstance(row, dict)
            and row.get("type") == "Failed"
            and row.get("status") == "True"
            for row in conditions
        )
    )


def _completed_capture(
    store: S3Uploader, prefix: str, identity: tuple[str, str, str], after: str | None
) -> dict[str, str] | None:
    """Resume scanning for one completed archive of the exact failed Job UID."""
    if after is not None and not _capture_folder(prefix, after):
        after = None
    for folder in store.list_prefixes(prefix, after=after):
        if not _capture_folder(prefix, folder):
            continue
        expected = {
            "s3_prefix": f"s3://{store.bucket}/{folder}",
            "status": "resources_captured",
        }
        if _archived_object(store, folder + "capture-complete.json", 4096) == expected:
            job = _archived_object(store, folder + "job.json", 4 * 1024**2)
            if _matches_archived_job(job, identity):
                return expected
        # The parent saves this position if a later read hits the helper deadline.
        print(f"{ARCHIVE_CURSOR_PREFIX}{folder}", file=sys.stderr, flush=True)
    return None


def _no_pod_snapshot(
    client: KubernetesServiceAccountClient,
    namespace: str,
    name: str,
    observed_creation: str,
) -> tuple[dict[str, Any], str] | None:
    """Read the same Job incarnation that the no-Pod rule observed."""
    if not re.fullmatch(r"[0-9]{1,16}", observed_creation):
        raise ValueError("No-Pod alert has an invalid Job creation time")
    job = client.request(f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}")
    metadata = job.get("metadata", {})
    uid = metadata.get("uid")
    created = metadata.get("creationTimestamp")
    if (
        metadata.get("namespace") != namespace
        or metadata.get("name") != name
        or not isinstance(uid, str)
        or not re.fullmatch(r"[A-Za-z0-9-]{1,128}", uid)
        or not isinstance(created, str)
    ):
        raise ValueError("Captured Job has an invalid identity")
    if parse_aware_rfc3339_utc(created).timestamp() != int(observed_creation):
        return None
    return job, uid


def _publish_capture(
    uploader: S3Uploader, root: Path, prefix: str, receipt: dict[str, str]
) -> dict[str, str]:
    """Publish a completion marker after all capture artifacts."""
    _report_stage("artifact_upload")
    uploader.upload_directory(root, prefix)
    complete = root / "capture-complete.json"
    complete.write_text(json.dumps(receipt) + "\n")
    _report_stage("completion_upload")
    uploader.upload_file(complete, prefix + "/capture-complete.json")
    return receipt


def _archive_controller_event(
    settings: FailureLogUploadSettings, uploader: S3Uploader, alert: dict[str, Any]
) -> dict[str, str]:
    """Archive the retained event at the same key across retries and expirations."""
    observation = controller_event_alert(alert.get("native_event"))
    if observation is None or observation["labels"] != alert["labels"]:
        raise ValueError("The controller event does not match its archive identity")
    labels = observation["labels"]
    prefix = settings.object_prefix(
        "job",
        labels["namespace"],
        labels["job_name"],
        f"controller-event-{labels['event_uid']}",
    )
    receipt = {
        "s3_prefix": f"s3://{settings.bucket}/{prefix}/",
        "status": "resources_captured",
    }
    _report_stage("archive_lookup")
    if _archived_object(uploader, prefix + "/capture-complete.json", 4096) == receipt:
        return receipt
    with tempfile.TemporaryDirectory(prefix="ihv-batch-diagnostics-") as directory:
        root = Path(directory)
        event = observation.pop("native_event")
        (root / "controller-event.json").write_text(json.dumps(event, indent=2) + "\n")
        (root / "alert.json").write_text(json.dumps(observation, indent=2) + "\n")
        return _publish_capture(uploader, root, prefix, receipt)


def archive_alert(
    alert: dict[str, Any], *, archive_after: str | None = None
) -> dict[str, str]:
    """Persist alert evidence and native diagnostics, publishing a completion marker last.

    A missing or unidentified Job remains an explicitly unknown outcome. Other API or
    upload failures propagate so the next poll retries without recording a capture.
    """
    target = failure_target(alert)
    if target is None:
        raise ValueError("The alert is not an owned batch failure.")
    namespace, name = target
    settings = FailureLogUploadSettings.from_environment()
    settings.require_credentials()
    uploader = S3Uploader(
        settings.endpoint_url,
        settings.bucket,
        settings.access_key_id,
        settings.secret_access_key,
        settings.region,
    )
    if alert["labels"]["alertname"] == CONTROLLER_EVENT_ALERT:
        return _archive_controller_event(settings, uploader, alert)
    reference = terminal_job_reference(alert_resource_name(alert))
    if reference is not None:
        _report_stage("archive_lookup")
        receipt = _completed_capture(
            uploader,
            settings.object_prefix("job", namespace, name, ""),
            (namespace, *reference),
            archive_after,
        )
        if receipt is not None:
            return receipt
    prefix = settings.object_prefix("job", namespace, name, utc_now_compact())
    with tempfile.TemporaryDirectory(prefix="ihv-batch-diagnostics-") as directory:
        root = Path(directory)
        labels = alert["labels"]
        expected_uid = labels.get("job_uid")
        no_pod = labels["alertname"] == "IHVBatchJobNoPod"
        (root / "alert.json").write_text(json.dumps(alert, indent=2) + "\n")
        receipt = {
            "s3_prefix": f"s3://{settings.bucket}/{prefix}/",
            "status": "resource_missing_outcome_unknown",
        }
        if not no_pod and (
            not isinstance(expected_uid, str) or not UID_PATTERN.fullmatch(expected_uid)
        ):
            return _publish_capture(uploader, root, prefix, receipt)

        client = KubernetesServiceAccountClient.from_environment()
        status = "resources_captured"
        selectors: list[str] = []
        _report_stage("workload_read")
        try:
            if no_pod:
                snapshot = _no_pod_snapshot(
                    client,
                    namespace,
                    name,
                    labels.get("job_created_unix", ""),
                )
                if snapshot is None:
                    status = "resource_missing_outcome_unknown"
                else:
                    job, uid = snapshot
                    (root / "job.json").write_text(json.dumps(job) + "\n")
                    selectors.append(f"involvedObject.kind=Job,involvedObject.uid={uid}")
            elif not capture_workload_bundle(
                client,
                root,
                namespace,
                resource_type="job",
                resource_name=name,
                tail_lines=2000,
                expected_job_uid=expected_uid,
            ):
                status = "resource_missing_outcome_unknown"
        except KubernetesApiError as error:
            if error.status_code != 404:
                raise
            status = "resource_missing_outcome_unknown"
        if not no_pod:
            job_file = root / "job.json"
            job_uid = expected_uid
            if job_file.exists():
                job_uid = json.loads(job_file.read_text()).get("metadata", {}).get("uid")
            # Events are independent of log availability and explain scheduling and eviction.
            pods_file = root / "pods.json"
            pods = (
                json.loads(pods_file.read_text()).get("items", [])
                if pods_file.exists()
                else []
            )
            selectors = [
                f"involvedObject.kind={kind},involvedObject.uid={uid}"
                for kind, uid in (
                    ("Job", job_uid),
                    *(("Pod", pod.get("metadata", {}).get("uid")) for pod in pods),
                )
                if isinstance(uid, str) and UID_PATTERN.fullmatch(uid)
            ]
        _report_stage("event_read")
        for index, selector in enumerate(selectors):
            events = client.request(
                f"/api/v1/namespaces/{namespace}/events",
                query={"fieldSelector": selector},
            )
            (root / f"events-{index}.json").write_text(json.dumps(events) + "\n")
        receipt["status"] = status
        return _publish_capture(uploader, root, prefix, receipt)


def main() -> int:
    """Run one bounded helper capture without sending application notifications."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alert-file", required=True, type=Path)
    parser.add_argument("--archive-after")
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                archive_alert(
                    json.loads(args.alert_file.read_text()), archive_after=args.archive_after
                )
            )
        )
        return 0
    except (Exception, SystemExit) as error:
        detail: dict[str, Any] = {"error_type": type(error).__name__}
        if isinstance(error, KubernetesApiError):
            detail.update(source="kubernetes", status_code=error.status_code)
        elif isinstance(error, urllib.error.HTTPError):
            detail.update(source="object_store", status_code=error.code)
        elif isinstance(error, urllib.error.URLError):
            detail.update(source="object_store_transport")
        elif isinstance(error, SystemExit):
            detail.update(source="configuration")
        print(json.dumps(detail), file=sys.stderr)
        return 1


__all__ = [
    "ARCHIVE_CURSOR_PREFIX",
    "CAPTURE_STAGE_PREFIX",
    "CAPTURE_STAGES",
    "archive_alert",
    "main",
]


if __name__ == "__main__":
    raise SystemExit(main())
