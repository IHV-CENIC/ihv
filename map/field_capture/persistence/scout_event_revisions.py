"""Edit, retain, and restore owner-scoped Scout records with immutable database versions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping
from uuid import UUID

from map.field_capture.persistence.ownership import (
    FieldCaptureNotFoundError,
    FieldCaptureRevisionConflictError,
)
from common.postgres.json_adapter import json_adapter


@dataclass(frozen=True)
class ScoutEventRevisionRepository:
    """Apply record changes while the schema trigger stores every resulting state."""

    connection: Any
    schema: str

    def edit_event(self, event_id: UUID, owner_id: str, changes: Mapping[str, object]) -> int:
        """Replace editable fields of one live owned event at the expected revision."""

        with self.connection, self.connection.cursor() as cursor:
            revision, record, deleted_at = self._lock_event(cursor, event_id, owner_id)
            if deleted_at is not None:
                raise FieldCaptureNotFoundError(str(event_id))
            self._require_revision(revision, changes["expected_revision"])
            updated_record = dict(record)
            existing_metadata = updated_record.get("metadata")
            metadata = dict(existing_metadata) if isinstance(existing_metadata, dict) else {}
            metadata["title"] = changes["title"] or None
            metadata["transcript_draft"] = changes["transcript_draft"] or None
            updated_record.update(
                {
                    "event_type": changes["event_type"],
                    "severity": changes["severity"],
                    "visibility": changes["visibility"],
                    "text": changes["text"],
                    "longitude": changes["longitude"],
                    "latitude": changes["latitude"],
                    "metadata": metadata,
                }
            )
            cursor.execute(
                f"""
                update {self.schema}.field_capture_events
                set event_type = %s, severity = %s, visibility = %s, text = %s,
                    record = %s,
                    geom = ST_SetSRID(ST_MakePoint(%s, %s), 4326),
                    updated_at = now()
                where event_id = %s and owner_id = %s and deleted_at is null
                returning revision
                """,
                (
                    changes["event_type"],
                    changes["severity"],
                    changes["visibility"],
                    changes["text"],
                    json_adapter(updated_record),
                    changes["longitude"],
                    changes["latitude"],
                    event_id,
                    owner_id,
                ),
            )
            return int(cursor.fetchone()[0])

    def delete_event(self, event_id: UUID, owner_id: str, expected_revision: int) -> int:
        """Hide one owned event while retaining its row, media, and versions."""

        with self.connection, self.connection.cursor() as cursor:
            revision, _, deleted_at = self._lock_event(cursor, event_id, owner_id)
            if deleted_at is not None:
                raise FieldCaptureNotFoundError(str(event_id))
            self._require_revision(revision, expected_revision)
            cursor.execute(
                f"""
                update {self.schema}.field_capture_events
                set deleted_at = now(), updated_at = now()
                where event_id = %s and owner_id = %s and deleted_at is null
                returning revision
                """,
                (event_id, owner_id),
            )
            return int(cursor.fetchone()[0])

    def list_versions(self, event_id: UUID, owner_id: str) -> list[dict[str, object]]:
        """Return every retained state to its owner, including versions of deleted records."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select version.revision, version.operation, version.changed_at,
                       version.snapshot
                from {self.schema}.field_capture_event_versions as version
                join {self.schema}.field_capture_events as event
                  on event.event_id = version.event_id
                where version.event_id = %s and event.owner_id = %s
                order by version.revision desc
                """,
                (event_id, owner_id),
            )
            rows = cursor.fetchall()
        if not rows:
            raise FieldCaptureNotFoundError(str(event_id))
        return [
            {
                "revision": int(row[0]),
                "operation": str(row[1]),
                "changed_at": row[2].isoformat(),
                "snapshot": row[3],
            }
            for row in rows
        ]

    def restore_version(
        self, event_id: UUID, owner_id: str, target_revision: int, expected_revision: int
    ) -> int:
        """Copy one non-deleted historical state into a new current version."""

        with self.connection, self.connection.cursor() as cursor:
            current_revision, _, _ = self._lock_event(cursor, event_id, owner_id)
            self._require_revision(current_revision, expected_revision)
            cursor.execute(
                f"""
                select snapshot from {self.schema}.field_capture_event_versions
                where event_id = %s and revision = %s
                """,
                (event_id, target_revision),
            )
            row = cursor.fetchone()
            if row is None:
                raise FieldCaptureNotFoundError(str(event_id))
            snapshot = row[0]
            if snapshot["deleted_at"] is not None:
                raise FieldCaptureRevisionConflictError(
                    "A deleted version cannot be restored."
                )
            cursor.execute(
                f"""
                update {self.schema}.field_capture_events
                set session_id = %s, event_type = %s, severity = %s,
                    visibility = %s, observed_at = %s, text = %s, record = %s,
                    geom = ST_SetSRID(ST_MakePoint(%s, %s), 4326),
                    deleted_at = null, updated_at = now()
                where event_id = %s and owner_id = %s
                returning revision
                """,
                (
                    snapshot["session_id"],
                    snapshot["event_type"],
                    snapshot["severity"],
                    snapshot["visibility"],
                    snapshot["observed_at"],
                    snapshot["text"],
                    json_adapter(snapshot["record"]),
                    snapshot["longitude"],
                    snapshot["latitude"],
                    event_id,
                    owner_id,
                ),
            )
            return int(cursor.fetchone()[0])

    def _lock_event(
        self, cursor: Any, event_id: UUID, owner_id: str
    ) -> tuple[int, dict[str, object], object]:
        cursor.execute(
            f"""
            select revision, record, deleted_at
            from {self.schema}.field_capture_events
            where event_id = %s and owner_id = %s
            for update
            """,
            (event_id, owner_id),
        )
        row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(event_id))
        return int(row[0]), dict(row[1]), row[2]

    @staticmethod
    def _require_revision(current: int, expected: object) -> None:
        if current != expected:
            raise FieldCaptureRevisionConflictError(
                "This record changed. Reload it before making another change."
            )


__all__ = ["ScoutEventRevisionRepository"]
