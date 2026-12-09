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
    :class:`k8s.failure_logging.k8s_failure_alert_state_kubernetes.KubernetesAnnotationStateStore`,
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


def previous_status(
    state: dict[str, Any],
    *,
    namespace: str,
    resource_type: str,
    resource_name: str,
) -> str:
    """Return the last recorded status for one workload, if present."""

    resources = state.get("resources")
    if not isinstance(resources, dict):
        return ""
    record = resources.get(resource_key(namespace, resource_type, resource_name), {})
    if not isinstance(record, dict):
        return ""
    status = record.get("status")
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
    """Record the latest workload status and preserve its transition start time."""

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


__all__ = [
    "DEFAULT_STATE_FILE",
    "FileAlertStateStore",
    "STATUS_FAILING",
    "STATUS_OK",
    "empty_state",
    "load_state",
    "previous_status",
    "record_status",
    "resource_key",
    "resource_label",
    "state_file_path",
    "write_state",
]
