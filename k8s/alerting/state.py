"""Persist transition state for the shared Kubernetes failure-alert helper."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
import sys
from pathlib import Path
from typing import Any

from common.io.json_helpers import (
    write_json_object_atomically as _write_json_object_atomically,
)
from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset


DEFAULT_STATE_FILE = "/tmp/ihv-k8s-failure-alert-state.json"
STATUS_FAILING = "failing"
STATUS_OK = "ok"
THREAD_KEY = "thread"


def state_file_path(explicit_path: str) -> Path:
    """Resolve the explicit or environment-configured alert state path."""

    return Path(
        explicit_path or os.environ.get("FAILURE_ALERT_STATE_FILE") or DEFAULT_STATE_FILE
    )


def empty_state() -> dict[str, Any]:
    """Return an empty versioned alert-state document."""

    return {"version": 1, "resources": {}}


def load_state(path: Path) -> dict[str, Any]:
    """Load alert state, resetting missing, invalid, or malformed documents."""

    if not path.exists():
        return empty_state()
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"WARNING: could not read alert state {path}: {exc}", file=sys.stderr)
        return empty_state()
    if not isinstance(state, dict):
        print(f"WARNING: alert state {path} was not a JSON object; resetting", file=sys.stderr)
        return empty_state()
    if not isinstance(state.get("resources"), dict):
        state["resources"] = {}
    state.setdefault("version", 1)
    return state


def write_state(path: Path, state: dict[str, Any]) -> None:
    """Persist alert state atomically without masking the wrapped job result."""

    try:
        _write_json_object_atomically(path, state)
    except OSError as exc:
        print(f"WARNING: could not write alert state {path}: {exc}", file=sys.stderr)


@dataclass(frozen=True)
class FileAlertStateStore:
    """Read and write alert state in one local JSON file.

    It has the ``load`` and ``write`` methods of
    :class:`k8s.alerting.state_kubernetes.KubernetesAnnotationStateStore`,
    so a caller can persist state without knowing its backend.

    Attributes:
        path: JSON state file.
    """

    path: Path

    def load(self) -> dict[str, Any]:
        """Return the stored state, or an empty state for a missing or invalid file.

        Returns:
            The state document that :func:`load_state` reads.
        """

        return load_state(self.path)

    def write(self, state: dict[str, Any]) -> None:
        """Replace the stored state atomically. A write error prints a warning.

        Args:
            state: Updated alert state document.
        """

        write_state(self.path, state)


def resource_key(namespace: str, resource_type: str, resource_name: str) -> str:
    """Return a stable JSON key for one workload identity."""

    return json.dumps(
        [namespace, resource_type, resource_name],
        separators=(",", ":"),
        ensure_ascii=True,
    )


def resource_label(namespace: str, resource_type: str, resource_name: str) -> str:
    """Return the human-readable workload label used in logs and subjects."""

    return f"{resource_type}/{resource_name}"


def status_record(
    state: dict[str, Any],
    *,
    namespace: str,
    resource_type: str,
    resource_name: str,
) -> dict[str, Any]:
    """Return the stored record of one workload, or an empty record when there is none.

    Args:
        state: Alert state document.
        namespace: Workload namespace.
        resource_type: Workload kind.
        resource_name: Workload name.

    Returns:
        The record itself, not a copy, or a new empty mapping.
    """

    resources = state.get("resources")
    if not isinstance(resources, dict):
        return {}
    record = resources.get(resource_key(namespace, resource_type, resource_name), {})
    return record if isinstance(record, dict) else {}


def previous_status(
    state: dict[str, Any],
    *,
    namespace: str,
    resource_type: str,
    resource_name: str,
) -> str:
    """Return the last recorded status for one workload, if present."""

    status = status_record(
        state, namespace=namespace, resource_type=resource_type, resource_name=resource_name
    ).get("status")
    return status if isinstance(status, str) else ""


def record_status(
    state: dict[str, Any],
    *,
    namespace: str,
    resource_type: str,
    resource_name: str,
    status: str,
    exit_code: str,
    reason: str,
) -> None:
    """Record the latest workload status and keep its transition start time and thread."""

    resources = state.get("resources")
    if not isinstance(resources, dict):
        resources = {}
        state["resources"] = resources
    key = resource_key(namespace, resource_type, resource_name)
    previous = resources.get(key, {})
    previous_status = previous.get("status") if isinstance(previous, dict) else ""
    now = _utc_now_iso_offset()
    status_since = (
        previous.get("status_since")
        if isinstance(previous, dict) and previous_status == status
        else now
    )
    resources[key] = {
        "namespace": namespace,
        "resource_type": resource_type,
        "resource_name": resource_name,
        "status": status,
        "status_since": status_since,
        "last_seen_at": now,
        "last_exit_code": exit_code,
        "last_reason": reason,
    }
    if isinstance(previous, dict) and THREAD_KEY in previous:
        resources[key][THREAD_KEY] = previous[THREAD_KEY]


def record_thread(
    state: dict[str, Any],
    *,
    namespace: str,
    resource_type: str,
    resource_name: str,
    thread: dict[str, str],
) -> None:
    """Store the message thread of one workload in its record.

    Args:
        state: Mutable state document. The workload must already have a status record.
        namespace: Workload namespace.
        resource_type: Workload kind.
        resource_name: Workload name.
        thread: Compact thread value, which :func:`record_status` keeps.

    Raises:
        KeyError: If the workload has no status record.
    """

    state["resources"][resource_key(namespace, resource_type, resource_name)][THREAD_KEY] = (
        thread
    )


__all__ = [
    "DEFAULT_STATE_FILE",
    "FileAlertStateStore",
    "STATUS_FAILING",
    "STATUS_OK",
    "THREAD_KEY",
    "empty_state",
    "load_state",
    "previous_status",
    "record_status",
    "record_thread",
    "resource_key",
    "resource_label",
    "state_file_path",
    "status_record",
    "write_state",
]
