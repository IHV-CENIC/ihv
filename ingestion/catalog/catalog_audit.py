"""Own catalog mutation metadata and filesystem audit persistence.

Live and local catalog components share the change-source label. The local audit owner also
persists ingestion events, global audit rows, and per-record JSONL history under one root.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from typing import Any, Mapping

from ingestion.catalog.local_catalog_layout import LocalCatalogLayout
from common.io.json_helpers import load_json_object_if_exists, write_json
from common.values.time_helpers import utc_now_iso


def catalog_change_source() -> str:
    """Return the audit source label applied to every catalog mutation.

    Returns:
        Configured source label, or the stable local-catalog default.
    """

    return os.environ.get("MAP_INGESTION_CHANGE_SOURCE", "local_catalog_store")


@dataclass(frozen=True)
class LocalCatalogAudit:
    """Append local catalog events and previous-state-aware audit history.

    Attributes:
        layout: Directory contract locating the shared logs and record history.
    """

    layout: LocalCatalogLayout

    def write_event_json(
        self,
        path: Path,
        payload: Mapping[str, Any],
        *,
        event_type: str,
        dataset_id: str,
        record_type: str,
        record_id: str | None = None,
    ) -> Path:
        """Replace one catalog JSON record and append its ingestion event.

        Args:
            path: Destination catalog JSON document.
            payload: New JSON-compatible record state.
            event_type: Stable mutation action name.
            dataset_id: Dataset associated with the event.
            record_type: Logical catalog record category.
            record_id: Optional record identity distinct from ``dataset_id``.

        Returns:
            The path that now holds the persisted record.
        """

        previous = _replace_catalog_json(path, payload)
        self.write_event(
            event_type,
            dataset_id,
            payload,
            previous_state=previous,
            record_type=record_type,
            record_id=record_id,
        )
        return path

    def write_record_json(
        self,
        path: Path,
        payload: Mapping[str, Any],
        *,
        record_type: str,
        record_id: str,
        action: str,
    ) -> Path:
        """Replace one catalog JSON record and append only its audit history.

        Args:
            path: Destination catalog JSON document.
            payload: New JSON-compatible record state.
            record_type: Logical catalog record category.
            record_id: Stable record identity within the category.
            action: Mutation action recorded for the change.

        Returns:
            The path that now holds the persisted record.
        """

        previous = _replace_catalog_json(path, payload)
        self.write_record(
            record_type,
            record_id,
            action,
            payload,
            previous_state=previous,
        )
        return path

    def write_event(
        self,
        event_type: str,
        dataset_id: str,
        payload: Mapping[str, Any],
        *,
        previous_state: Mapping[str, Any] | None = None,
        record_type: str = "dataset",
        record_id: str | None = None,
    ) -> None:
        """Append an ingestion event and its matching audit-history entries.

        Args:
            event_type: Stable mutation action name.
            dataset_id: Dataset associated with the event.
            payload: New JSON-compatible record state.
            previous_state: Optional state replaced by the mutation.
            record_type: Logical catalog record category.
            record_id: Optional record identity distinct from ``dataset_id``.
        """

        created_at = utc_now_iso(timespec="seconds")
        resolved_record_id = record_id or dataset_id
        event = {
            "event_type": event_type,
            "dataset_id": dataset_id,
            "payload": dict(payload),
            "previous_state": (dict(previous_state) if previous_state is not None else None),
            "record_id": resolved_record_id,
            "record_type": record_type,
            "source": catalog_change_source(),
            "created_at": created_at,
            "updated_at": created_at,
        }
        _append_jsonl_record(self.layout.event_log_path, event)
        self.write_record(
            record_type,
            resolved_record_id,
            event_type,
            payload,
            previous_state=previous_state,
            created_at=created_at,
        )

    def write_record(
        self,
        record_type: str,
        record_id: str,
        action: str,
        new_state: Mapping[str, Any],
        *,
        previous_state: Mapping[str, Any] | None = None,
        created_at: str | None = None,
    ) -> None:
        """Append one global and per-record catalog audit row.

        Args:
            record_type: Logical catalog record category.
            record_id: Stable record identity within the category.
            action: Mutation action recorded for the change.
            new_state: JSON-compatible state after the mutation.
            previous_state: Optional state replaced by the mutation.
            created_at: Optional timestamp shared with a paired ingestion event.
        """

        timestamp = created_at or utc_now_iso(timespec="seconds")
        audit_event = {
            "action": action,
            "created_at": timestamp,
            "new_state": dict(new_state),
            "previous_state": (dict(previous_state) if previous_state is not None else None),
            "record_id": record_id,
            "record_type": record_type,
            "source": catalog_change_source(),
            "updated_at": timestamp,
        }
        _append_jsonl_record(self.layout.audit_log_path, audit_event)
        history_name = f"{_safe_history_name(record_id)}.jsonl"
        _append_jsonl_record(self.layout.history_dir / record_type / history_name, audit_event)


def _replace_catalog_json(path: Path, payload: Mapping[str, Any]) -> dict[str, Any] | None:
    """Overwrite one catalog JSON document and return the state it replaced.

    Args:
        path: Destination catalog JSON document.
        payload: New JSON-compatible record state.

    Returns:
        The previously persisted object, or ``None`` when the record is new.
    """

    previous = load_json_object_if_exists(path)
    write_json(path, dict(payload), create_parents=True, sort_keys=True)
    return previous


def _safe_history_name(record_id: str) -> str:
    """Normalize a record identifier into a filesystem-safe history filename.

    Args:
        record_id: Logical catalog record identity.

    Returns:
        Non-empty filename stem containing only portable characters.
    """

    return re.sub(r"[^A-Za-z0-9_.-]+", "_", record_id).strip("._") or "record"


def _append_jsonl_record(path: Path, payload: Mapping[str, Any]) -> None:
    """Append one JSON object to a JSONL file, creating parent directories.

    Args:
        path: Destination JSONL file.
        payload: JSON-compatible row to append.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(payload), sort_keys=True) + "\n")


__all__ = ["LocalCatalogAudit", "catalog_change_source"]
