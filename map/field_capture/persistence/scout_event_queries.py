"""Persist display-safe private and public Field Capture Scout event reads.

Private and public queries establish distinct access predicates before sharing optional filter
terms and delegating display projection. Route-window reads and media storage identities remain
with their focused persistence owners.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from map.field_capture.persistence.scout_event_projection import ScoutEvent as _ScoutEvent
from map.field_capture.persistence.scout_event_projection import (
    scout_event_from_database_row as _scout_event_from_database_row,
)


@dataclass(frozen=True)
class ScoutEventQueryRepository:
    """Query owner-visible and intentionally public Scout events through PostGIS.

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
        owner_id: str | None,
        *,
        deleted_only: bool = False,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
    ) -> list[_ScoutEvent]:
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

        conditions = ["event.owner_id = %s"] if owner_id is not None else []
        conditions.append(
            "event.deleted_at is not null" if deleted_only else "event.deleted_at is null"
        )
        parameters: list[object] = [owner_id] if owner_id is not None else []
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

    def list_scout_owners(self) -> list[str]:
        """List owner IDs with retained Scout records for a verified admin."""

        with self.connection, self.connection.cursor() as cursor:
            cursor.execute(
                f"select distinct owner_id from {self.schema}.field_capture_events "
                "order by owner_id"
            )
            return [str(row[0]) for row in cursor.fetchall()]

    def list_public_scout_events(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        source: str | None = None,
        user: str | None = None,
    ) -> list[_ScoutEvent]:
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

        conditions = ["event.visibility = 'public'", "event.deleted_at is null"]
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

    def _list_scout_events(
        self, conditions: list[str], parameters: list[object]
    ) -> list[_ScoutEvent]:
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
                       nullif(event.record #>> '{{metadata,title}}', ''),
                       nullif(event.record #>> '{{metadata,transcript_draft}}', ''),
                       event.revision, event.deleted_at,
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
        return [_scout_event_from_database_row(row) for row in rows]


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


__all__ = ["ScoutEventQueryRepository"]
