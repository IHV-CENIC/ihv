"""Field Capture direct session, event, and private-media persistence regressions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

import map.field_capture.media_job_projection as media_job_projection_module
import map.field_capture.scout_event_queries as scout_event_queries_module
from map.field_capture.capture_records import CaptureRecordRepository
from map.field_capture.media_job_projection import (
    MediaProcessingJob,
    media_processing_job_from_database_row,
)
from map.field_capture.media_records import MediaRecordRepository
from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.repository import FieldCaptureRepository
from map.field_capture.scout_event_projection import (
    ScoutEvent,
    media_records_from_database,
    scout_event_from_database_row,
)
from map.field_capture.scout_event_queries import ScoutEventQueryRepository
from map.field_capture.scout_event_visibility import ScoutEventVisibilityRepository
from map.field_capture.scout_routes import ScoutRouteRepository


class _Cursor:
    """Record DB-API statements and supply ordered query results."""

    def __init__(self, connection: "_Connection") -> None:
        self.connection = connection

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(self, query: str, parameters: object = None) -> None:
        self.connection.queries.append((query, parameters))

    def fetchone(self) -> object:
        return self.connection.rows.pop(0)


class _Connection:
    """Provide the transaction and cursor surface used by direct record owners."""

    def __init__(self, rows: list[object] | None = None) -> None:
        self.rows = list(rows or [])
        self.queries: list[tuple[str, object]] = []

    def __enter__(self) -> "_Connection":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def cursor(self) -> _Cursor:
        return _Cursor(self)


def _install_json_adapter(monkeypatch: pytest.MonkeyPatch) -> type:
    """Install a visible psycopg JSON adapter test double."""

    class Json:
        """Retain the JSON-compatible value passed to psycopg."""

        def __init__(self, value: object) -> None:
            self.value = value

    monkeypatch.setitem(
        __import__("sys").modules,
        "psycopg2.extras",
        SimpleNamespace(Json=Json),
    )
    return Json


def test_repository_binds_direct_record_owners_without_forwarding_methods() -> None:
    """Keep the aggregate on reconnection and schema composition only."""

    connection = _Connection()
    repository = FieldCaptureRepository(connection)

    assert repository.capture_records == CaptureRecordRepository(connection, "gis")
    assert repository.media_records == MediaRecordRepository(connection, "gis")
    assert repository.scout_event_queries == ScoutEventQueryRepository(connection, "gis")
    assert repository.scout_event_visibility == ScoutEventVisibilityRepository(
        connection, "gis"
    )
    assert repository.scout_routes == ScoutRouteRepository(connection, "gis")
    assert "scout_events" not in FieldCaptureRepository.__dict__
    for method_name in (
        "create_session",
        "add_track_point",
        "create_event",
        "create_pending_media",
        "media_storage",
        "public_media_storage",
        "require_owned_media_parent",
        "list_scout_events",
        "list_public_scout_events",
        "set_event_visibility",
        "list_track_points",
        "list_public_track_points",
    ):
        assert method_name not in FieldCaptureRepository.__dict__

    repository_source = Path("map/field_capture/repository.py").read_text(encoding="utf-8")
    route_source = Path("map/field_capture/api_capture_routes.py").read_text(encoding="utf-8")
    media_service_source = Path("map/field_capture/media_service.py").read_text(
        encoding="utf-8"
    )
    assert "field_capture_sessions" not in repository_source
    assert "field_capture_media" not in repository_source
    assert ".capture_records.create_session" in route_source
    assert ".capture_records.add_track_point" in route_source
    assert ".capture_records.create_event" in route_source
    assert ".media_records.create_pending_media" in media_service_source
    assert ".media_records.media_storage" in media_service_source
    assert ".media_records.public_media_storage" in media_service_source


def test_scout_event_projection_owns_display_records_without_query_exports() -> None:
    """Keep row and JSON projection out of the access-scoped query owner."""

    event_id = uuid4()
    session_id = uuid4()
    observed_at = datetime.fromisoformat("2026-08-14T12:00:00+00:00")

    event = scout_event_from_database_row(
        (
            event_id,
            session_id,
            "owner_123",
            "scout_observation",
            "high",
            "public",
            observed_at,
            "Leafroll pressure",
            -122.4,
            38.5,
            "scout-mode",
            "North block canopy",
            "Scout transcript",
            3,
            None,
            '[{"media_id": "media-1"}]',
        )
    )

    assert isinstance(event, ScoutEvent)
    assert event.to_api_record() == {
        "event_id": str(event_id),
        "session_id": str(session_id),
        "owner_id": "owner_123",
        "event_type": "scout_observation",
        "severity": "high",
        "visibility": "public",
        "observed_at": "2026-08-14T12:00:00+00:00",
        "text": "Leafroll pressure",
        "longitude": -122.4,
        "latitude": 38.5,
        "source": "scout-mode",
        "title": "North block canopy",
        "revision": 3,
        "deleted_at": None,
        "media": [{"media_id": "media-1"}],
    }
    assert (
        event.to_api_record(include_private_draft=True)["transcript_draft"]
        == "Scout transcript"
    )
    older_row = (
        event_id,
        None,
        "owner_123",
        "note",
        "info",
        "private",
        observed_at,
        "Older note",
        -122.4,
        38.5,
        "ihv-map-web",
        None,
        None,
        1,
        None,
        "[]",
    )
    assert scout_event_from_database_row(older_row).to_api_record()["title"] is None
    assert media_records_from_database({"media_id": "not-a-list"}) == []
    assert scout_event_queries_module.__all__ == ["ScoutEventQueryRepository"]
    assert not hasattr(scout_event_queries_module, "ScoutEvent")
    assert not hasattr(scout_event_queries_module, "media_records_from_database")


def test_media_job_projection_owns_the_claimed_worker_record() -> None:
    """Normalize queue rows without coupling the worker record to SQL persistence."""

    job_id = uuid4()
    media_id = uuid4()

    job = media_processing_job_from_database_row(
        (
            str(job_id),
            str(media_id),
            "ihv-cenic",
            "IHV/SCOUT/user/session/media/audio.webm",
            "audio",
            "audio/webm",
            "42",
        )
    )

    assert job == MediaProcessingJob(
        job_id=job_id,
        media_id=media_id,
        bucket="ihv-cenic",
        object_key="IHV/SCOUT/user/session/media/audio.webm",
        media_kind="audio",
        content_type="audio/webm",
        content_length=42,
    )
    assert media_job_projection_module.__all__ == [
        "MediaProcessingJob",
        "media_processing_job_from_database_row",
    ]


def test_scout_event_visibility_owner_requires_the_verified_event_owner() -> None:
    """Persist visibility directly and retain non-enumerating owner mismatch behavior."""

    event_id = uuid4()
    connection = _Connection(rows=[("public",), None])
    visibility = ScoutEventVisibilityRepository(connection, "gis")

    assert visibility.set_event_visibility(event_id, "user_123", "public") == "public"
    query, parameters = connection.queries[0]
    assert "where event_id = %s and owner_id = %s" in query
    assert parameters == ("public", event_id, "user_123")

    with pytest.raises(FieldCaptureNotFoundError, match=str(event_id)):
        visibility.set_event_visibility(event_id, "different_user", "private")


def test_capture_record_owner_preserves_session_track_and_event_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Persist capture writes with the same ownership and geometry boundaries."""

    json_type = _install_json_adapter(monkeypatch)
    connection = _Connection(rows=[(1,), (1,)])
    records = CaptureRecordRepository(connection, "gis")
    owner_id = "user_123"
    session_id = records.create_session(
        owner_id,
        datetime.fromisoformat("2026-07-29T12:00:00+00:00"),
        {"source": "scout-mode"},
    )
    point_id = records.add_track_point(
        session_id,
        owner_id,
        {
            "observed_at": "2026-07-29T12:01:00+00:00",
            "accuracy_meters": 2.5,
            "longitude": -122.4,
            "latitude": 38.5,
        },
    )
    event_id = records.create_event(
        owner_id,
        {
            "session_id": session_id,
            "event_type": "scout_observation",
            "severity": "high",
            "visibility": "private",
            "observed_at": "2026-07-29T12:02:00+00:00",
            "text": "Leafroll pressure",
            "longitude": -122.4,
            "latitude": 38.5,
        },
    )

    queries = [query for query, _ in connection.queries]
    assert len({session_id, point_id, event_id}) == 3
    assert "insert into gis.field_capture_sessions" in queries[0]
    assert "select 1 from gis.field_capture_sessions" in queries[1]
    assert "insert into gis.field_capture_track_points" in queries[2]
    assert "select 1 from gis.field_capture_sessions" in queries[3]
    assert "insert into gis.field_capture_events" in queries[4]
    assert isinstance(connection.queries[0][1][3], json_type)  # type: ignore[index]
    assert isinstance(connection.queries[2][1][8], json_type)  # type: ignore[index]
    assert isinstance(connection.queries[4][1][8], json_type)  # type: ignore[index]


def test_media_record_owner_preserves_parent_checks_and_playback_storage_lookups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Authorize upload parents plus private and public playback storage reads."""

    json_type = _install_json_adapter(monkeypatch)
    session_id = uuid4()
    event_id = uuid4()
    media_id = uuid4()
    connection = _Connection(
        rows=[
            (1,),
            (1,),
            ("ihv-cenic", "IHV/SCOUT/user/media.wav", 42, "processed", "audio/wav"),
        ]
    )
    records = MediaRecordRepository(connection, "gis")

    records.create_pending_media(
        media_id=media_id,
        owner_id="user_123",
        session_id=session_id,
        event_id=event_id,
        bucket="ihv-cenic",
        object_key="IHV/SCOUT/user/media.wav",
        media_kind="audio",
        content_type="audio/wav",
        content_length=42,
        filename="media.wav",
    )

    assert records.media_storage(media_id, "user_123") == {
        "bucket": "ihv-cenic",
        "object_key": "IHV/SCOUT/user/media.wav",
        "content_length": 42,
        "processing_status": "processed",
        "content_type": "audio/wav",
    }
    queries = [query for query, _ in connection.queries]
    assert "select 1 from gis.field_capture_sessions" in queries[0]
    assert "select 1 from gis.field_capture_events" in queries[1]
    assert "insert into gis.field_capture_media" in queries[2]
    assert "from gis.field_capture_media" in queries[3]
    assert isinstance(connection.queries[2][1][9], json_type)  # type: ignore[index]

    public_connection = _Connection(
        rows=[
            (
                "ihv-cenic",
                "IHV/SCOUT/public/media.wav",
                43,
                "processed",
                "audio/wav",
            )
        ]
    )
    assert MediaRecordRepository(public_connection, "gis").public_media_storage(media_id) == {
        "bucket": "ihv-cenic",
        "object_key": "IHV/SCOUT/public/media.wav",
        "content_length": 43,
        "processing_status": "processed",
        "content_type": "audio/wav",
    }
    public_query, public_parameters = public_connection.queries[0]
    assert "join gis.field_capture_events as event" in public_query
    assert "event.visibility = 'public'" in public_query
    assert public_parameters == (media_id,)

    with pytest.raises(FieldCaptureNotFoundError, match=str(media_id)):
        MediaRecordRepository(_Connection(rows=[None]), "gis").media_storage(
            media_id, "user_123"
        )
    with pytest.raises(FieldCaptureNotFoundError, match=str(media_id)):
        MediaRecordRepository(_Connection(rows=[None]), "gis").public_media_storage(media_id)
