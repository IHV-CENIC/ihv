"""Field Capture private and public Scout route-owner regressions."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest

from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.scout_routes import ScoutRouteRepository


class _Cursor:
    """Record DB-API statements and provide queued single- and multi-row results."""

    def __init__(self, connection: "_Connection") -> None:
        self.connection = connection

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(self, query: str, parameters: object = None) -> None:
        self.connection.queries.append((query, parameters))

    def fetchone(self) -> object:
        return self.connection.single_rows.pop(0)

    def fetchall(self) -> list[tuple[object, ...]]:
        return self.connection.multi_rows.pop(0)


class _Connection:
    """Provide the transaction surface required by the Scout route owner."""

    def __init__(
        self,
        *,
        single_rows: list[object],
        multi_rows: list[list[tuple[object, ...]]] | None = None,
    ) -> None:
        self.single_rows = list(single_rows)
        self.multi_rows = list(multi_rows or [])
        self.queries: list[tuple[str, object]] = []

    def __enter__(self) -> "_Connection":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def cursor(self) -> _Cursor:
        return _Cursor(self)


def test_private_scout_route_requires_the_verified_session_owner() -> None:
    """Authorize the session before returning its bounded route window."""

    session_id = uuid4()
    observed_at = datetime.fromisoformat("2026-07-29T12:00:00+00:00")
    point_time = datetime.fromisoformat("2026-07-29T12:01:00+00:00")
    connection = _Connection(
        single_rows=[(1,)],
        multi_rows=[[(point_time, -122.4, 38.5, 2.5)]],
    )

    points = ScoutRouteRepository(connection, "gis").list_track_points(
        session_id, "user_123", observed_at
    )

    assert points == [
        {
            "observed_at": point_time.isoformat(),
            "longitude": -122.4,
            "latitude": 38.5,
            "accuracy_meters": 2.5,
        }
    ]
    ownership_query, ownership_parameters = connection.queries[0]
    route_query, route_parameters = connection.queries[1]
    assert "field_capture_sessions" in ownership_query
    assert ownership_parameters == (session_id, "user_123")
    assert "field_capture_track_points" in route_query
    assert route_parameters[0:2] == (session_id, "user_123")


def test_public_scout_route_derives_its_window_only_from_a_public_event() -> None:
    """Resolve route scope from the visibility-gated event rather than caller input."""

    event_id = uuid4()
    session_id = uuid4()
    observed_at = datetime.fromisoformat("2026-07-29T12:00:00+00:00")
    connection = _Connection(
        single_rows=[(session_id, "public_owner", observed_at)],
        multi_rows=[[]],
    )

    assert ScoutRouteRepository(connection, "gis").list_public_track_points(event_id) == []

    event_query, event_parameters = connection.queries[0]
    route_query, route_parameters = connection.queries[1]
    assert "event_id = %s and visibility = 'public'" in event_query
    assert event_parameters == (event_id,)
    assert "field_capture_track_points" in route_query
    assert route_parameters[0:2] == (session_id, "public_owner")


def test_public_scout_route_hides_private_or_missing_events() -> None:
    """Return the common not-found contract when no public event establishes access."""

    event_id = uuid4()

    with pytest.raises(FieldCaptureNotFoundError, match=str(event_id)):
        ScoutRouteRepository(_Connection(single_rows=[None]), "gis").list_public_track_points(
            event_id
        )
