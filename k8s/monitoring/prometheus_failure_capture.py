"""Archive independent batch failures through the existing Kubernetes and S3 owners."""

from __future__ import annotations

import argparse
from bisect import bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http.client import HTTPException
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any
import urllib.error

from common.config.environment import text_env
from common.values.time_helpers import parse_aware_rfc3339_utc, utc_now_compact
from k8s.failure_logging.failure_log_upload import S3Uploader
from k8s.failure_logging.failure_log_upload_settings import FailureLogUploadSettings
from k8s.failure_logging.k8s_failure_alert_state_kubernetes import encode_alert_state
from k8s.failure_logging.k8s_failure_capture import capture_workload_bundle
from k8s.monitoring.prometheus_alert_contract import (
    alert_resource_name,
    alert_series_key,
    terminal_job_reference,
)
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient


STATE_KEY = "prometheus_failure_captures"
_CONTROLLER_EVENT_ALERT = "IHVBatchJobControllerRejection"
ALERTS = frozenset(
    {
        "IHVBatchJobFailed",
        "IHVBatchJobDisappeared",
        "IHVBatchJobNoPod",
        _CONTROLLER_EVENT_ALERT,
    }
)
_NAME = re.compile(r"[a-z0-9](?:[-a-z0-9]{0,251}[a-z0-9])?")
_UID = re.compile(r"[A-Za-z0-9-]{1,128}")
SPLAT_JOB_PREFIXES = ("video-splat-", "colmap-sfm-", "train-3dgs-", "export-splat-")
_RECEIPT_CHECKS_PER_POLL = 4
_CONTROLLER_PAGE_SIZE = 64
_CONTROLLER_PENDING_LIMIT = 16
_CONTROLLER_RECEIPT_LIMIT = 128
# Reserve 32 KiB of the Kubernetes annotation allowance for ordinary alert changes.
_CONTROLLER_STATE_BUDGET = 224 * 1024
_CAPTURE_STAGE_PREFIX = "Capture stage: "
_ARCHIVE_CURSOR_PREFIX = "Capture archive cursor: "
_CAPTURE_STAGES = {
    "archive_lookup",
    "workload_read",
    "event_read",
    "artifact_upload",
    "completion_upload",
}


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
        or not name.startswith(SPLAT_JOB_PREFIXES)
        or not _NAME.fullmatch(name)
    ):
        return None
    return "ihv-cenic", name


def _controller_event_alert(event: object) -> dict[str, Any] | None:
    """Project one owned FailedCreate event into an archive-only observation."""
    if not isinstance(event, dict) or event.get("reason") != "FailedCreate":
        return None
    metadata, job = event.get("metadata"), event.get("involvedObject")
    if not isinstance(metadata, dict) or not isinstance(job, dict):
        return None
    source = event.get("source")
    controller = event.get("reportingComponent") or (
        source.get("component") if isinstance(source, dict) else None
    )
    event_uid, job_uid = metadata.get("uid"), job.get("uid")
    created = metadata.get("creationTimestamp")
    if (
        controller != "job-controller"
        or metadata.get("namespace") != "ihv-cenic"
        or job.get("namespace") != "ihv-cenic"
        or job.get("kind") != "Job"
        or not isinstance(event_uid, str)
        or not _UID.fullmatch(event_uid)
        or not isinstance(job_uid, str)
        or not _UID.fullmatch(job_uid)
        or not isinstance(created, str)
    ):
        return None
    try:
        started = parse_aware_rfc3339_utc(created).isoformat()
    except ValueError:
        return None
    alert = {
        "labels": {
            "alertname": _CONTROLLER_EVENT_ALERT,
            "namespace": "ihv-cenic",
            "team": "ihv",
            "job_name": job.get("name"),
            "job_uid": job_uid,
            "event_uid": event_uid,
        },
        "activeAt": started,
        "native_event": {
            **event,
            "metadata": {
                key: metadata[key]
                for key in ("name", "namespace", "uid", "creationTimestamp", "resourceVersion")
                if key in metadata
            },
        },
    }
    return alert if failure_target(alert) is not None else None


@dataclass(frozen=True)
class ControllerEventPage:
    """One bounded native Event API page and its continuation."""

    alerts: Mapping[tuple[str, str], dict[str, Any]]
    cursor: str = ""
    following: str = ""


def controller_event_cursor(state: Mapping[str, Any]) -> str:
    """Read the saved page cursor from the batch capture queue."""
    cursor = (state.get(STATE_KEY) or {}).get("controller_event_cursor", "")
    return cursor if isinstance(cursor, str) else ""


def controller_failure_alerts(
    client: KubernetesServiceAccountClient | None = None, *, cursor: str = ""
) -> ControllerEventPage:
    """Read one page of native Splat Pod creation rejections."""
    client = (
        client if client is not None else KubernetesServiceAccountClient.from_environment()
    )
    path = "/api/v1/namespaces/ihv-cenic/events"
    query = {
        "fieldSelector": "involvedObject.kind=Job,reason=FailedCreate",
        "limit": str(_CONTROLLER_PAGE_SIZE),
    }
    if cursor:
        query["continue"] = cursor
    try:
        payload = client.request(path, query=query, timeout=5)
    except KubernetesApiError as error:
        if error.status_code != 410 or not cursor:
            raise
        cursor = ""
        payload = client.request(
            path,
            query={key: value for key, value in query.items() if key != "continue"},
            timeout=5,
        )
    if (
        not isinstance(payload, dict)
        or not isinstance(items := payload.get("items"), list)
        or not isinstance(metadata := payload.get("metadata", {}), dict)
        or not isinstance(following := metadata.get("continue", ""), str)
    ):
        raise ValueError("Invalid Kubernetes controller event page")
    alerts = {
        alert_series_key(alert): alert
        for item in items
        if (alert := _controller_event_alert(item)) is not None
    }
    return ControllerEventPage(alerts, cursor, following)


def _report_stage(stage: str) -> None:
    """Flush the current operation so the parent can identify a timed-out stage."""
    print(f"{_CAPTURE_STAGE_PREFIX}{stage}", file=sys.stderr, flush=True)


def _capture_identity(parts: list[str]) -> tuple[str, ...]:
    """Use the confirmed Job UID in place of the alert activation time."""
    return tuple(parts[:2] if terminal_job_reference(parts[1]) else parts)


def _capture_keys(entries: dict[str, Any]) -> dict[tuple[str, ...], str]:
    """Index receipts and retries by stable identity without changing stored keys."""
    result: dict[tuple[str, ...], str] = {}
    for key, entry in entries.items():
        identity = _capture_identity(json.loads(key))
        prior = result.get(identity)
        if prior is None or entry.get("attempts", 0) > entries[prior].get("attempts", 0):
            result[identity] = key
    return result


def _job_is_gone(
    client: KubernetesServiceAccountClient, namespace: str, name: str, uid: str
) -> bool:
    """Look up the named Job and keep its receipt when the result is uncertain."""
    path = f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}"
    try:
        result = client.request(path, timeout=2)
    except KubernetesApiError as error:
        return error.status_code == 404
    except (HTTPException, OSError, ValueError):
        return False
    metadata = result.get("metadata") if isinstance(result, Mapping) else None
    return (
        isinstance(metadata, Mapping)
        and metadata.get("namespace") == namespace
        and metadata.get("name") == name
        and isinstance(found := metadata.get("uid"), str)
        and re.fullmatch(r"[A-Za-z0-9-]{1,128}", found) is not None
        and found != uid
    )


def _retire_inactive_receipts(
    captured_keys: dict[tuple[str, ...], str],
    current: Mapping[tuple[str, ...], Any],
    queue: dict[str, Any],
) -> None:
    """Rotate bounded native checks over confirmed receipts absent from this poll."""
    candidates = sorted(
        identity
        for identity in captured_keys
        if len(identity) == 2 and identity not in current
    )
    if not candidates:
        queue.pop("receipt_cursor", None)
        return
    try:
        client = KubernetesServiceAccountClient.from_environment()
    except OSError:
        return
    cursor = tuple(queue.get("receipt_cursor", ()))
    start = bisect_right(candidates, cursor)
    selected = (candidates[start:] + candidates[:start])[:_RECEIPT_CHECKS_PER_POLL]
    for identity in selected:
        namespace, resource = identity
        reference = terminal_job_reference(resource)
        if (
            namespace == "ihv-cenic"
            and reference is not None
            and reference[0].startswith(SPLAT_JOB_PREFIXES)
            and _NAME.fullmatch(reference[0])
            and _job_is_gone(client, namespace, *reference)
        ):
            del captured_keys[identity]
    if len(candidates) > _RECEIPT_CHECKS_PER_POLL:
        queue["receipt_cursor"] = list(selected[-1])
    else:
        queue.pop("receipt_cursor", None)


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
        print(f"{_ARCHIVE_CURSOR_PREFIX}{folder}", file=sys.stderr, flush=True)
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
    observation = _controller_event_alert(alert.get("native_event"))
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
    if alert["labels"]["alertname"] == _CONTROLLER_EVENT_ALERT:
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
            not isinstance(expected_uid, str) or not _UID.fullmatch(expected_uid)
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
                if isinstance(uid, str) and _UID.fullmatch(uid)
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


def _controller_receipt(identity: tuple[str, ...]) -> bool:
    """Identify a native observation by its distinct archive resource name."""
    return identity[1].startswith(_CONTROLLER_EVENT_ALERT + "[")


def _fits_controller_budget(state: dict[str, Any], queue: dict[str, Any]) -> bool:
    """Keep controller intake below the reserved share of the persisted annotation."""
    try:
        return len(encode_alert_state({**state, STATE_KEY: queue})) <= _CONTROLLER_STATE_BUDGET
    except ValueError:
        return False


def capture_job_failure_alerts(
    alerts: Mapping[tuple[str, str], dict[str, Any]],
    state: dict[str, Any],
    *,
    controller_events: ControllerEventPage | None = None,
    persist: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[bool, bool]:
    """Capture up to two failures per poll, independently of email transition deduplication.

    Returns state-change and capture-failure flags. A failed capture does not suppress its
    notification. Captures retry on later polls even when notification already succeeded.
    """
    if text_env("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES") != "1":
        return False, False
    previous = state.get(STATE_KEY) or {"pending": {}, "captured": {}}
    queue = json.loads(json.dumps(previous))
    captured = queue["captured"]
    captured_keys = _capture_keys(captured)
    pending_keys = _capture_keys(queue["pending"])
    pending = queue["pending"] = {
        key: queue["pending"][key]
        for identity, key in pending_keys.items()
        if identity not in captured_keys
    }
    native_pending = sum(
        _controller_receipt(identity)
        for identity, key in pending_keys.items()
        if key in pending
    )
    at_pending_limit = False
    over_budget = False
    current: dict[tuple[str, ...], dict[str, Any]] = {}
    observed = controller_events.alerts if controller_events is not None else {}
    for identity, alert in {**alerts, **observed}.items():
        if failure_target(alert) is not None:
            parts = [*identity, alert.get("activeAt", "")]
            capture_identity = _capture_identity(parts)
            current[capture_identity] = alert
            if capture_identity not in captured_keys and capture_identity not in pending_keys:
                key = json.dumps(parts)
                pending[key] = {"alert": json.loads(json.dumps(alert)), "attempts": 0}
                if _controller_receipt(capture_identity):
                    if native_pending >= _CONTROLLER_PENDING_LIMIT:
                        del pending[key]
                        at_pending_limit = True
                        continue
                    if not _fits_controller_budget(state, queue):
                        del pending[key]
                        over_budget = True
                        continue
                    native_pending += 1
                pending_keys[capture_identity] = key
    if controller_events is not None:
        wait_for_drain = at_pending_limit or (over_budget and native_pending > 0)
        following = controller_events.cursor if wait_for_drain else controller_events.following
        if following:
            queue["controller_event_cursor"] = following
        else:
            queue.pop("controller_event_cursor", None)
    if at_pending_limit or over_budget:
        print("WARNING: Batch capture deferred controller events.", file=sys.stderr)
    keys = sorted(pending)
    cursor = queue.get("cursor", "")
    # Rotate after the last attempt, including failed attempts, to avoid starvation.
    keys = [k for k in keys if k > cursor] + [k for k in keys if k <= cursor]
    failed = False
    for key in keys[:2]:
        entry = pending[key]
        queue["cursor"] = key
        entry["attempts"] += 1
        # Persist pending work before starting a helper that may itself be killed.
        state[STATE_KEY] = queue
        if persist is not None:
            persist(state)
        try:
            with tempfile.TemporaryDirectory(prefix="ihv-alert-capture-") as directory:
                path = Path(directory) / "alert.json"
                path.write_text(json.dumps(entry["alert"]))
                command = [
                    sys.executable,
                    "-m",
                    "k8s.monitoring.prometheus_failure_capture",
                    "--alert-file",
                    str(path),
                ]
                if isinstance(after := entry.get("archive_after"), str):
                    command.extend(("--archive-after", after))
                completed = subprocess.run(
                    command,
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=45,
                )
                receipt = json.loads(completed.stdout)
                if (
                    not isinstance(receipt, dict)
                    or not isinstance(receipt.get("s3_prefix"), str)
                    or not receipt["s3_prefix"].startswith("s3://")
                ):
                    raise ValueError("The capture receipt is invalid.")
                captured[key] = receipt
                captured_keys[_capture_identity(json.loads(key))] = key
                del pending[key]
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            failed = True
            detail: dict[str, Any] = {"error_type": type(error).__name__}
            if (
                isinstance(error, (subprocess.TimeoutExpired, subprocess.CalledProcessError))
                and error.stderr
            ):
                stderr = (
                    error.stderr.decode("utf-8", errors="replace")
                    if isinstance(error.stderr, bytes)
                    else error.stderr
                )
                for line in reversed(stderr.splitlines()):
                    if line.startswith(_ARCHIVE_CURSOR_PREFIX):
                        entry["archive_after"] = line.removeprefix(_ARCHIVE_CURSOR_PREFIX)
                        break
            if isinstance(error, subprocess.TimeoutExpired) and error.stderr:
                stderr = error.stderr.decode("utf-8", errors="replace")
                for line in reversed(stderr.splitlines()):
                    if line.startswith(_CAPTURE_STAGE_PREFIX):
                        stage = line.removeprefix(_CAPTURE_STAGE_PREFIX)
                        if stage in _CAPTURE_STAGES:
                            detail["stage"] = stage
                            break
            elif isinstance(error, subprocess.CalledProcessError) and error.stderr:
                try:
                    payload = json.loads(error.stderr.splitlines()[-1])
                    for field in ["source", "error_type"]:
                        value = payload.get(field)
                        if isinstance(value, str) and re.fullmatch(r"[a-zA-Z_]{1,64}", value):
                            detail[field] = value
                    if isinstance(payload.get("status_code"), int):
                        detail["status_code"] = payload["status_code"]
                except (ValueError, AttributeError, IndexError):
                    pass
            entry["last_error"] = detail
            print(f"Batch diagnostic capture failed: {json.dumps(detail)}", file=sys.stderr)
    # Keep UID receipts across metric gaps until their native Job is gone.
    _retire_inactive_receipts(captured_keys, current, queue)
    complete_page = (
        controller_events is not None
        and not controller_events.cursor
        and not controller_events.following
    )
    retained_controller = set(
        sorted(
            (
                identity
                for identity in captured_keys
                if _controller_receipt(identity) and (not complete_page or identity in current)
            ),
            key=lambda identity: (identity in current, identity[-1], identity),
        )[-_CONTROLLER_RECEIPT_LIMIT:]
    )
    queue["captured"] = {
        key: captured[key]
        for identity, key in captured_keys.items()
        if identity in retained_controller
        or (not _controller_receipt(identity) and (len(identity) == 2 or identity in current))
    }
    for capture_identity, alert in current.items():
        if capture_identity in captured_keys:
            alert["diagnostic_capture"] = captured[captured_keys[capture_identity]]
    changed = queue != previous
    if changed:
        state[STATE_KEY] = queue
        if persist is not None:
            persist(state)
    return changed, failed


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


if __name__ == "__main__":
    raise SystemExit(main())
