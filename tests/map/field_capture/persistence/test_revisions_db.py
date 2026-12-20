"""Exercise Scout version triggers and recovery against an isolated PostGIS database.

Each test uses the temporary PostgreSQL 18 server of ``postgres_socket``. The schema setup
creates the PostGIS extension, so the host must have PostGIS for PostgreSQL 18.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from map.field_capture.persistence.ownership import (
    FieldCaptureNotFoundError,
    FieldCaptureRevisionConflictError,
)
from map.field_capture.persistence.repository import FieldCaptureRepository
from tests.support.postgres_runtime_test_support import postgres_socket as postgres_socket


def test_versions_keep_original_edits_deletion_and_recovery(postgres_socket: str) -> None:
    """A hidden record and its media survive while every state remains immutable."""

    import psycopg2
    from psycopg2.extras import register_uuid

    connection = psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    register_uuid(conn_or_curs=connection)
    schema = f"scout_test_{uuid4().hex[:12]}"
    repository = FieldCaptureRepository(connection, schema=schema)
    try:
        repository.initialize()
        event_id = repository.capture_records.create_event(
            "owner",
            {
                "session_id": None,
                "event_type": "note",
                "severity": "info",
                "visibility": "public",
                "observed_at": "2026-09-24T00:00:00+00:00",
                "text": "Original note",
                "longitude": -122.4,
                "latitude": 38.5,
                "metadata": {"title": "Original title", "source": "ihv-map-web"},
            },
        )
        media_id = uuid4()
        repository.media_records.create_pending_media(
            media_id=media_id,
            owner_id="owner",
            session_id=None,
            event_id=event_id,
            bucket="test-bucket",
            object_key=f"test/{media_id}",
            media_kind="photo",
            content_type="image/jpeg",
            content_length=10,
            filename="original.jpg",
        )

        assert [
            (item["revision"], item["operation"])
            for item in repository.scout_event_revisions.list_versions(event_id, "owner")
        ] == [(1, "created")]
        assert (
            repository.scout_event_revisions.edit_event(
                event_id,
                "owner",
                {
                    "expected_revision": 1,
                    "event_type": "note",
                    "severity": "high",
                    "visibility": "public",
                    "text": "Edited note",
                    "title": "Edited title",
                    "transcript_draft": "Draft",
                    "longitude": -122.3,
                    "latitude": 38.6,
                },
            )
            == 2
        )
        with pytest.raises(FieldCaptureRevisionConflictError):
            repository.scout_event_revisions.edit_event(
                event_id,
                "owner",
                {"expected_revision": 1},
            )
        assert (
            repository.scout_event_visibility.set_event_visibility(
                event_id, "owner", "private"
            )
            == "private"
        )
        assert repository.scout_event_revisions.delete_event(event_id, "owner", 3) == 4
        assert repository.scout_event_queries.list_scout_events("owner") == []
        assert repository.scout_event_queries.list_public_scout_events() == []
        assert (
            len(repository.scout_event_queries.list_scout_events("owner", deleted_only=True))
            == 1
        )
        assert (
            repository.media_records.media_storage(media_id, "owner")["object_key"]
            == f"test/{media_id}"
        )
        versions = repository.scout_event_revisions.list_versions(event_id, "owner")
        assert [(item["revision"], item["operation"]) for item in versions] == [
            (4, "deleted"),
            (3, "updated"),
            (2, "updated"),
            (1, "created"),
        ]
        assert versions[-1]["snapshot"]["record"]["metadata"]["title"] == "Original title"
        with pytest.raises(FieldCaptureNotFoundError):
            repository.scout_event_revisions.list_versions(event_id, "other")

        assert repository.scout_event_revisions.restore_version(event_id, "owner", 1, 4) == 5
        restored = repository.scout_event_queries.list_scout_events("owner")
        assert len(restored) == 1
        assert (restored[0].title, restored[0].text, restored[0].revision) == (
            "Original title",
            "Original note",
            5,
        )
        assert len(repository.scout_event_queries.list_public_scout_events()) == 1
        repository.initialize()
        assert len(repository.scout_event_revisions.list_versions(event_id, "owner")) == 5

        with pytest.raises(psycopg2.Error), connection, connection.cursor() as cursor:
            cursor.execute(
                f"delete from {schema}.field_capture_event_versions where event_id = %s",
                (event_id,),
            )
        assert len(repository.scout_event_revisions.list_versions(event_id, "owner")) == 5
    finally:
        with connection, connection.cursor() as cursor:
            cursor.execute(f"drop schema if exists {schema} cascade")
        connection.close()


def test_upgrade_backfills_existing_note_before_new_changes(postgres_socket: str) -> None:
    """The first upgraded schema stores the existing note as its baseline."""

    import psycopg2
    from psycopg2.extras import register_uuid

    connection = psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    register_uuid(conn_or_curs=connection)
    schema = f"scout_test_{uuid4().hex[:12]}"
    repository = FieldCaptureRepository(connection, schema=schema)
    try:
        repository.initialize()
        with connection, connection.cursor() as cursor:
            cursor.execute(
                f"drop trigger field_capture_event_next_revision "
                f"on {schema}.field_capture_events"
            )
            cursor.execute(
                f"drop trigger field_capture_event_save_version "
                f"on {schema}.field_capture_events"
            )
            cursor.execute(f"drop table {schema}.field_capture_event_versions")
        event_id = repository.capture_records.create_event(
            "owner",
            {
                "event_type": "note",
                "severity": "info",
                "visibility": "private",
                "observed_at": "2026-09-24T00:00:00+00:00",
                "text": "Pre-upgrade note",
                "longitude": -122.4,
                "latitude": 38.5,
                "metadata": {"title": "Pre-upgrade title"},
            },
        )
        with connection, connection.cursor() as cursor:
            cursor.execute(
                f"update {schema}.field_capture_events "
                "set created_at = now() - interval '30 days' where event_id = %s",
                (event_id,),
            )
        repository.initialize()
        versions = repository.scout_event_revisions.list_versions(event_id, "owner")
        assert [(item["revision"], item["operation"]) for item in versions] == [
            (1, "baseline")
        ]
        assert versions[0]["snapshot"]["record"]["metadata"]["title"] == "Pre-upgrade title"
        with connection, connection.cursor() as cursor:
            cursor.execute(
                f"select created_at from {schema}.field_capture_events where event_id = %s",
                (event_id,),
            )
            created_at = cursor.fetchone()[0]
        assert versions[0]["changed_at"] > created_at.isoformat()
    finally:
        with connection, connection.cursor() as cursor:
            cursor.execute(f"drop schema if exists {schema} cascade")
        connection.close()
