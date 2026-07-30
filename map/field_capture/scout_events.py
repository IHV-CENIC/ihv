"""Persist display-safe Field Capture Scout event reads and visibility changes.

Private and public queries establish distinct access predicates before sharing the optional
filter and projection helpers. Route-window reads and media storage identities remain with
their focused persistence owners.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from typing import Any
from uuid import UUID

from map.field_capture.persistence import FieldCaptureNotFoundError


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
    media: list[dict[str, object]]

    def to_api_record(self) -> dict[str, object]:
        """Serialize the display-safe record returned to a private or public API caller.

        Returns:
            A JSON-compatible event record that omits bucket and object-key storage identities.
        """

        return {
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
            "media": self.media,
        }


@dataclass(frozen=True)
class ScoutEventRepository:
    """Query Scout events and update their explicit visibility through PostGIS.

    The aggregate Field Capture repository constructs this value per operation. Private and
    public entry points add their own access predicate before sharing display projection and
    optional filters, so a future query cannot widen visibility by accident.

    Attributes:
        connection: Open psycopg2-compatible connection for the current operation.
        schema: Trusted Field Capture PostGIS schema name.
    """

    connection: Any
    schema: str

    def list_scout_events(
        self,
        owner_id: str,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
    ) -> list[ScoutEvent]:
        """List one owner's Scout records with display-safe media metadata.

        Args:
            owner_id: Verified Better Auth subject that scopes every returned event.
            date_from: Optional inclusive lower observation-time bound.
            date_to: Optional inclusive upper observation-time bound.
            event_type: Optional exact event-type filter.
            severity: Optional exact severity filter.
            source: Optional exact ``record.metadata.source`` filter.

        Returns:
            At most 250 newest records owned by ``owner_id`` without storage identities.
        """

        conditions = ["event.owner_id = %s"]
        parameters: list[object] = [owner_id]
        filter_conditions, filter_parameters = _scout_event_filter_terms(
            date_from=date_from,
            date_to=date_to,
            event_type=event_type,
            severity=severity,
            source=source,
        )
        conditions.extend(filter_conditions)
        parameters.extend(filter_parameters)
        return self._list_scout_events(conditions, parameters)

    def list_public_scout_events(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        user: str | None = None,
    ) -> list[ScoutEvent]:
        """List explicitly public Scout events without allowing private rows into the query.

        Args:
            date_from: Optional inclusive lower observation-time bound.
            date_to: Optional inclusive upper observation-time bound.
            event_type: Optional exact event-type filter.
            severity: Optional exact severity filter.
            source: Optional exact ``record.metadata.source`` filter.
            user: Optional exact event-owner filter for public sharing views.

        Returns:
            At most 250 newest public records with display-safe media metadata.
        """

        conditions = ["event.visibility = 'public'"]
        parameters: list[object] = []
        filter_conditions, filter_parameters = _scout_event_filter_terms(
            date_from=date_from,
            date_to=date_to,
            event_type=event_type,
            severity=severity,
            source=source,
        )
        conditions.extend(filter_conditions)
        parameters.extend(filter_parameters)
        if user is not None:
            conditions.append("event.owner_id = %s")
            parameters.append(user)
        return self._list_scout_events(conditions, parameters)

    def set_event_visibility(self, event_id: UUID, owner_id: str, visibility: str) -> str:
        """Change one owner's explicit public/private visibility setting.

        Args:
            event_id: Scout event to update.
            owner_id: Verified Better Auth subject allowed to update the event.
            visibility: Validated private or public sharing state.

        Returns:
            Persisted visibility value.

        Raises:
            FieldCaptureNotFoundError: If the event is missing or belongs to another owner.
        """

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                update {self.schema}.field_capture_events
                set visibility = %s, updated_at = now()
                where event_id = %s and owner_id = %s
                returning visibility
                """,
                (visibility, event_id, owner_id),
            )
            row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(event_id))
        return str(row[0])

    def _list_scout_events(
        self, conditions: list[str], parameters: list[object]
    ) -> list[ScoutEvent]:
        """Run a display-safe Scout projection after the caller establishes access scope.

        Args:
            conditions: SQL conditions including the caller's owner or visibility predicate.
            parameters: DB-API parameters aligned with ``conditions``.

        Returns:
            Display-safe Scout events in newest-first order.
        """

        where_clause = " and ".join(conditions)
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select event.event_id, event.session_id, event.owner_id, event.event_type,
                       event.severity, event.visibility, event.observed_at, event.text,
                       st_x(event.geom), st_y(event.geom),
                       nullif(event.record #>> '{{metadata,source}}', ''),
                       coalesce(media.items, '[]'::json)
                from {self.schema}.field_capture_events as event
                left join lateral (
                    select json_agg(
                        json_build_object(
                            'media_id', media.media_id,
                            'media_kind', media.media_kind,
                            'content_type', media.content_type,
                            'processing_status', media.processing_status,
                            'transcript', media.transcript,
                            'filename', media.record ->> 'filename'
                        ) order by media.created_at
                    ) as items
                    from {self.schema}.field_capture_media as media
                    where media.event_id = event.event_id and media.owner_id = event.owner_id
                ) as media on true
                where {where_clause}
                order by event.observed_at desc
                limit 250
                """,
                parameters,
            )
            rows = cursor.fetchall()
        return [
            ScoutEvent(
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
                media=_media_records(row[11]),
            )
            for row in rows
        ]


def _media_records(value: object) -> list[dict[str, object]]:
    """Normalize psycopg's JSON return shape without widening Scout query callers.

    Args:
        value: JSON text or decoded database value returned by the media aggregation.

    Returns:
        Display-safe media records, or an empty list when the database value is not a list.
    """

    decoded = json.loads(value) if isinstance(value, str) else value
    return [dict(item) for item in decoded] if isinstance(decoded, list) else []


def _scout_event_filter_terms(
    *,
    date_from: datetime | None,
    date_to: datetime | None,
    event_type: str | None,
    severity: str | None,
    source: str | None,
) -> tuple[list[str], list[object]]:
    """Build optional Scout filters without selecting an owner or visibility boundary.

    Private and public query methods add their access-control condition before using these
    terms.

    Args:
        date_from: Optional inclusive lower observation-time bound.
        date_to: Optional inclusive upper observation-time bound.
        event_type: Optional exact event-type filter.
        severity: Optional exact severity filter.
        source: Optional exact ``record.metadata.source`` filter.

    Returns:
        SQL condition fragments and same-order DB-API parameters for supplied filters.
    """

    conditions: list[str] = []
    parameters: list[object] = []
    if date_from is not None:
        conditions.append("event.observed_at >= %s")
        parameters.append(date_from)
    if date_to is not None:
        conditions.append("event.observed_at <= %s")
        parameters.append(date_to)
    if event_type is not None:
        conditions.append("event.event_type = %s")
        parameters.append(event_type)
    if severity is not None:
        conditions.append("event.severity = %s")
        parameters.append(severity)
    if source is not None:
        conditions.append("coalesce(event.record #>> '{metadata,source}', '') = %s")
        parameters.append(source)
    return conditions, parameters


__all__ = ["ScoutEvent", "ScoutEventRepository"]
