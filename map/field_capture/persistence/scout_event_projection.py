"""Project persisted Scout events into display-safe API records."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
import json
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class ScoutEvent:
    """Represent one owner-visible or intentionally public Scout record.

    Attributes:
        event_id: Durable Scout event identifier.
        session_id: Optional GPS capture session associated with the event.
        owner_id: Better Auth subject that owns the event.
        event_type: Typed note or Scout-observation category.
        severity: Caller-selected display severity.
        visibility: Explicit private or public sharing state.
        observed_at: Event observation time in UTC.
        text: User-provided note content.
        longitude: WGS84 event longitude.
        latitude: WGS84 event latitude.
        source: Optional source value from event metadata.
        title: Optional user-entered title from event metadata.
        media: Display-safe attached-media records without storage identities.
    """

    event_id: UUID
    session_id: UUID | None
    owner_id: str
    event_type: str
    severity: str
    visibility: str
    observed_at: datetime
    text: str
    longitude: float
    latitude: float
    source: str | None
    title: str | None
    transcript_draft: str | None
    revision: int
    deleted_at: datetime | None
    media: list[dict[str, object]]

    def to_api_record(self, *, include_private_draft: bool = False) -> dict[str, object]:
        """Serialize the display-safe record returned to a private or public API caller.

        Returns:
            A JSON-compatible event record that omits bucket and object-key storage identities.
        """

        record: dict[str, object] = {
            "event_id": str(self.event_id),
            "session_id": str(self.session_id) if self.session_id else None,
            "owner_id": self.owner_id,
            "event_type": self.event_type,
            "severity": self.severity,
            "visibility": self.visibility,
            "observed_at": self.observed_at.isoformat(),
            "text": self.text,
            "longitude": self.longitude,
            "latitude": self.latitude,
            "source": self.source,
            "title": self.title,
            "revision": self.revision,
            "deleted_at": self.deleted_at.isoformat() if self.deleted_at else None,
            "media": self.media,
        }
        if include_private_draft:
            record["transcript_draft"] = self.transcript_draft
        return record


def media_records_from_database(value: object) -> list[dict[str, object]]:
    """Normalize the media aggregation returned by psycopg.

    Args:
        value: JSON text or decoded database value returned by the media aggregation.

    Returns:
        Display-safe media records, or an empty list when the database value is not a list.
    """

    decoded = json.loads(value) if isinstance(value, str) else value
    return [dict(item) for item in decoded] if isinstance(decoded, list) else []


def scout_event_from_database_row(row: Sequence[Any]) -> ScoutEvent:
    """Project one ordered Scout query row into its display-safe record.

    Args:
        row: Database values selected by the Scout event query repository.

    Returns:
        A typed Scout event with storage identities excluded from attached media.
    """

    return ScoutEvent(
        event_id=UUID(str(row[0])),
        session_id=UUID(str(row[1])) if row[1] is not None else None,
        owner_id=str(row[2]),
        event_type=str(row[3]),
        severity=str(row[4]),
        visibility=str(row[5]),
        observed_at=row[6],
        text=str(row[7]),
        longitude=float(row[8]),
        latitude=float(row[9]),
        source=str(row[10]) if row[10] is not None else None,
        title=str(row[11]) if row[11] is not None else None,
        transcript_draft=str(row[12]) if row[12] is not None else None,
        revision=int(row[13]),
        deleted_at=row[14],
        media=media_records_from_database(row[15]),
    )


__all__ = [
    "ScoutEvent",
    "media_records_from_database",
    "scout_event_from_database_row",
]
