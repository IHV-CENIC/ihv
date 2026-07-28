"""Persist Field Capture Scout visibility, record, and route-query boundaries.

This owner reads only display-safe Scout records and updates the explicit event visibility
flag. The aggregate repository supplies its reconnect-aware connection while retaining session
creation, media uploads, and asynchronous-media orchestration.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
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
class ScoutRecordRepository:
    """Run Scout visibility and route queries through one live PostGIS connection.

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

    def public_media_storage(self, media_id: UUID) -> dict[str, object]:
        """Return storage details only when the media belongs to a public Scout event.

        Args:
            media_id: Requested media identifier.

        Returns:
            Private storage identity and media state for a deliberately public attachment.

        Raises:
            FieldCaptureNotFoundError: If the media is absent or its event is not public.
        """

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select media.bucket, media.object_key, media.content_length,
                       media.processing_status, media.content_type
                from {self.schema}.field_capture_media as media
                join {self.schema}.field_capture_events as event
                  on event.event_id = media.event_id
                where media.media_id = %s and event.visibility = 'public'
                """,
                (media_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(media_id))
        return {
            "bucket": str(row[0]),
            "object_key": str(row[1]),
            "content_length": int(row[2]),
            "processing_status": str(row[3]),
            "content_type": str(row[4]),
        }

    def list_public_track_points(
        self, event_id: UUID, window_minutes: int = 15
    ) -> list[dict[str, object]]:
        """Return route context only for the public observation that owns the time window.

        Args:
            event_id: Public Scout event around which route context is requested.
            window_minutes: Inclusive route window before and after the observation time.

        Returns:
            Ordered WGS84 route points, or an empty list for an event without a session.

        Raises:
            FieldCaptureNotFoundError: If the event is absent or is not public.
        """

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select session_id, owner_id, observed_at
                from {self.schema}.field_capture_events
                where event_id = %s and visibility = 'public'
                """,
                (event_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise FieldCaptureNotFoundError(str(event_id))
        if row[0] is None:
            return []
        return self._list_track_points(
            UUID(str(row[0])), str(row[1]), row[2], window_minutes=window_minutes
        )

    def list_track_points(
        self,
        session_id: UUID,
        owner_id: str,
        observed_at: datetime,
        window_minutes: int = 15,
    ) -> list[dict[str, object]]:
        """Return an owned session's ordered route context around one Scout observation.

        Args:
            session_id: Session that owns the route points.
            owner_id: Verified Better Auth subject that scopes the session lookup.
            observed_at: Observation time at the center of the route window.
            window_minutes: Inclusive route window before and after ``observed_at``.

        Returns:
            Ordered WGS84 route points inside the requested time window.

        Raises:
            FieldCaptureNotFoundError: If the session is absent or belongs to another owner.
        """

        self._require_owned_session(session_id, owner_id)
        return self._list_track_points(session_id, owner_id, observed_at, window_minutes)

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

    def _list_track_points(
        self,
        session_id: UUID,
        owner_id: str,
        observed_at: datetime,
        window_minutes: int,
    ) -> list[dict[str, object]]:
        """Read one authorized session's ordered route points without repeating its guard.

        Args:
            session_id: Session that owns the route points.
            owner_id: Event/session owner selected by an already-authorized caller.
            observed_at: Observation time at the center of the route window.
            window_minutes: Inclusive route window before and after ``observed_at``.

        Returns:
            Ordered WGS84 route points inside the requested time window.
        """

        delta = timedelta(minutes=window_minutes)
        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"""
                select observed_at, st_x(geom), st_y(geom), accuracy_meters
                from {self.schema}.field_capture_track_points
                where session_id = %s and owner_id = %s
                  and observed_at between %s and %s
                order by observed_at
                """,
                (session_id, owner_id, observed_at - delta, observed_at + delta),
            )
            rows = cursor.fetchall()
        return [
            {
                "observed_at": row[0].isoformat(),
                "longitude": float(row[1]),
                "latitude": float(row[2]),
                "accuracy_meters": float(row[3]) if row[3] is not None else None,
            }
            for row in rows
        ]

    def _require_owned_session(self, session_id: UUID, owner_id: str) -> None:
        """Confirm that the requested route session belongs to the authenticated owner.

        Args:
            session_id: Session to authorize.
            owner_id: Verified Better Auth subject expected to own the session.

        Raises:
            FieldCaptureNotFoundError: If the session is absent or belongs to another owner.
        """

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"select 1 from {self.schema}.field_capture_sessions "
                "where session_id = %s and owner_id = %s",
                (session_id, owner_id),
            )
            if cursor.fetchone() is None:
                raise FieldCaptureNotFoundError(str(session_id))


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


__all__ = ["ScoutEvent", "ScoutRecordRepository"]
