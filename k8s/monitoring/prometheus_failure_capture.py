"""Queue owned batch failures and archive each one through a bounded child process.

The alert bridge calls :func:`capture_job_failure_alerts` once for each poll. The queue lives
in the bridge state under :data:`STATE_KEY`. Each attempt runs
:mod:`k8s.monitoring.prometheus_failure_archive` as a child process, so a stuck Kubernetes or
S3 read cannot hold the poll past its deadline.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Mapping
from http.client import HTTPException
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

from common.config.environment import text_env
from k8s.failure_logging.k8s_failure_alert_state_kubernetes import encode_alert_state
from k8s.monitoring.prometheus_alert_contract import terminal_job_reference
from k8s.monitoring.prometheus_failure_archive import (
    ARCHIVE_CURSOR_PREFIX,
    CAPTURE_STAGE_PREFIX,
    CAPTURE_STAGES,
)
from k8s.monitoring.prometheus_failure_targets import (
    CONTROLLER_EVENT_ALERT,
    JOB_NAME_PATTERN,
    SPLAT_JOB_PREFIXES,
    ControllerEventPage,
    failure_target,
)
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient


STATE_KEY = "prometheus_failure_captures"
_RECEIPT_CHECKS_PER_POLL = 4
_CONTROLLER_PENDING_LIMIT = 16
_CONTROLLER_RECEIPT_LIMIT = 128
# Reserve 32 KiB of the Kubernetes annotation allowance for ordinary alert changes.
_CONTROLLER_STATE_BUDGET = 224 * 1024


def controller_event_cursor(state: Mapping[str, Any]) -> str:
    """Read the saved page cursor from the batch capture queue."""
    cursor = (state.get(STATE_KEY) or {}).get("controller_event_cursor", "")
    return cursor if isinstance(cursor, str) else ""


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
            and JOB_NAME_PATTERN.fullmatch(reference[0])
            and _job_is_gone(client, namespace, *reference)
        ):
            del captured_keys[identity]
    if len(candidates) > _RECEIPT_CHECKS_PER_POLL:
        queue["receipt_cursor"] = list(selected[-1])
    else:
        queue.pop("receipt_cursor", None)


def _controller_receipt(identity: tuple[str, ...]) -> bool:
    """Identify a native observation by its distinct archive resource name."""
    return identity[1].startswith(CONTROLLER_EVENT_ALERT + "[")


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
                    "k8s.monitoring.prometheus_failure_archive",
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
                    if line.startswith(ARCHIVE_CURSOR_PREFIX):
                        entry["archive_after"] = line.removeprefix(ARCHIVE_CURSOR_PREFIX)
                        break
            if isinstance(error, subprocess.TimeoutExpired) and error.stderr:
                stderr = error.stderr.decode("utf-8", errors="replace")
                for line in reversed(stderr.splitlines()):
                    if line.startswith(CAPTURE_STAGE_PREFIX):
                        stage = line.removeprefix(CAPTURE_STAGE_PREFIX)
                        if stage in CAPTURE_STAGES:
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


__all__ = [
    "STATE_KEY",
    "capture_job_failure_alerts",
    "controller_event_cursor",
]
