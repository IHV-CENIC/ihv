"""Persistence, review, and audit helpers for the local catalog store."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.contracts import DatasetRecord, utc_timestamp


def review_reasons(record: DatasetRecord) -> list[str]:
    """Return review reasons for incomplete or ambiguous dataset metadata."""
    reasons: list[str] = []
    if record.processing_state == "needs_review":
        reasons.append("processing_state is needs_review")
    if record.asset_class != "sensor_timeseries" and not record.block_id:
        reasons.append("missing block_id for spatial media")
    if record.asset_class != "sensor_timeseries" and record.data.get("bbox") is None:
        reasons.append("missing bbox for spatial media")
    if record.data.get("assignment_confidence") in {"low", "needs_review"}:
        reasons.append("low or review-needed assignment confidence")
    if record.data.get("review_notes"):
        reasons.append("review_notes present")
    return reasons


def save_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Serialize a mapping to JSON, creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(dict(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")


def read_json(path: Path) -> dict[str, Any] | None:
    """Load a JSON object from disk when the file exists."""
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        return dict(json.load(handle))


def load_json_records(directory: Path) -> list[dict[str, Any]]:
    """Load all JSON records from a directory in stable filename order."""
    if not directory.exists():
        return []
    records = []
    for path in sorted(directory.glob("*.json")):
        with path.open("r", encoding="utf-8") as handle:
            records.append(dict(json.load(handle)))
    return records


def write_event_record(
    *,
    event_log_path: Path,
    audit_log_path: Path,
    history_dir: Path,
    event_type: str,
    dataset_id: str,
    payload: Mapping[str, Any],
    previous_state: Mapping[str, Any] | None = None,
    record_type: str = "dataset",
    record_id: str | None = None,
) -> None:
    """Append an ingestion event and matching audit history entries."""
    created_at = utc_timestamp()
    event = {
        "event_type": event_type,
        "dataset_id": dataset_id,
        "payload": dict(payload),
        "previous_state": dict(previous_state) if previous_state is not None else None,
        "record_id": record_id or dataset_id,
        "record_type": record_type,
        "source": change_source(),
        "created_at": created_at,
        "updated_at": created_at,
    }
    _append_jsonl_record(event_log_path, event)
    write_audit_record(
        audit_log_path=audit_log_path,
        history_dir=history_dir,
        record_type=record_type,
        record_id=record_id or dataset_id,
        action=event_type,
        new_state=payload,
        previous_state=previous_state,
        created_at=created_at,
    )


def write_audit_record(
    *,
    audit_log_path: Path,
    history_dir: Path,
    record_type: str,
    record_id: str,
    action: str,
    new_state: Mapping[str, Any],
    previous_state: Mapping[str, Any] | None = None,
    created_at: str | None = None,
) -> None:
    """Append catalog audit history globally and for one logical record."""
    timestamp = created_at or utc_timestamp()
    audit_event = {
        "action": action,
        "created_at": timestamp,
        "new_state": dict(new_state),
        "previous_state": dict(previous_state) if previous_state is not None else None,
        "record_id": record_id,
        "record_type": record_type,
        "source": change_source(),
        "updated_at": timestamp,
    }
    _append_jsonl_record(audit_log_path, audit_event)
    history_name = f"{safe_history_name(record_id)}.jsonl"
    _append_jsonl_record(history_dir / record_type / history_name, audit_event)


def change_source() -> str:
    """Return the audit change-source label for catalog mutations."""
    return os.environ.get("MAP_INGESTION_CHANGE_SOURCE", "local_catalog_store")


def safe_history_name(record_id: str) -> str:
    """Normalize a record identifier into a filesystem-safe history filename."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", record_id).strip("._") or "record"


def _append_jsonl_record(path: Path, payload: Mapping[str, Any]) -> None:
    """Append one JSON object to a JSONL file, creating parents as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(payload), sort_keys=True) + "\n")
