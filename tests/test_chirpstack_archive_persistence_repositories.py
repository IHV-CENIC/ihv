"""Local-archive receipt and delivery persistence ownership regressions."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest

from sensors.chirpstack.local_archive import delivery_repository, postgres_connection
from sensors.chirpstack.local_archive.contracts import ApplicationEvent, GatewayEvent
from sensors.chirpstack.local_archive.delivery_repository import (
    ArchiveDeliveryRepository,
)
from sensors.chirpstack.local_archive.receipt_repository import ArchiveReceiptRepository
from sensors.chirpstack.local_archive import schema as archive_schema
from sensors.chirpstack.local_archive.schema import SINKS


class _Cursor:
    """Record every statement and its parameters, in execution order."""

    def __init__(self) -> None:
        self.executions: list[tuple[str, object | None]] = []
        self.rowcount = 0

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, statement: str, parameters: object | None = None) -> None:
        self.executions.append((statement, parameters))

    def fetchone(self) -> tuple[int, ...]:
        return (1,)

    def __iter__(self) -> Iterator[tuple[Any, ...]]:
        return iter(())


class _Connection:
    """Hand out one prepared cursor and act as its own context manager."""

    def __init__(self, cursor: _Cursor) -> None:
        self.cursor_value = cursor

    def __enter__(self) -> "_Connection":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def cursor(self) -> _Cursor:
        return self.cursor_value

    def close(self) -> None:
        """Accept explicit connection cleanup after the schema transaction."""


def _use_cursor(monkeypatch: pytest.MonkeyPatch, cursor: _Cursor) -> list[str]:
    """Route every opened connection to one cursor and record each DSN."""

    dsns: list[str] = []

    def open_connection(dsn: str) -> _Connection:
        dsns.append(dsn)
        return _Connection(cursor)

    monkeypatch.setattr(postgres_connection, "open_postgres_connection", open_connection)
    return dsns


def test_archive_database_initialization_owns_connection_and_schema_transaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Open one connection, take an advisory lock, and create the schema in one transaction."""

    cursor = _Cursor()
    dsns = _use_cursor(monkeypatch, cursor)

    archive_schema.initialize_archive_database("archive-dsn")

    assert dsns == ["archive-dsn"]
    assert "pg_advisory_xact_lock" in cursor.executions[0][0]
    assert any(
        "create table if not exists ihv_archive.deliveries" in sql
        for sql, _ in cursor.executions
    )


def test_receipt_repository_commits_application_and_delivery_rows_together(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Write the application receipt and its delivery rows in one transaction."""

    cursor = _Cursor()
    dsns = _use_cursor(monkeypatch, cursor)
    event_id = uuid4()
    application_id = uuid4()
    event = ApplicationEvent(
        deduplication_id=event_id,
        event_time=datetime(2026, 8, 24, tzinfo=timezone.utc),
        event_time_ns=1_787_526_400_000_000_000,
        application_id=application_id,
        dev_eui="a8404111f05c5ef9",
        event_type="up",
        topic=f"application/{application_id}/device/a8404111f05c5ef9/event/up",
        payload={"deduplicationId": str(event_id)},
        raw_payload=b'{"event":"up"}',
        payload_sha256="a" * 64,
    )
    repository = ArchiveReceiptRepository("archive-dsn")

    repository.record_application_event(
        event,
        qos=1,
        retain=False,
        duplicate=True,
    )

    assert dsns == ["archive-dsn"]
    assert len(cursor.executions) == 2
    receipt_sql, receipt_parameters = cursor.executions[0]
    assert "insert into ihv_archive.application_events" in receipt_sql
    assert isinstance(receipt_parameters, tuple)
    assert receipt_parameters[0] == event_id
    assert receipt_parameters[-3:] == (1, False, True)
    delivery_sql, delivery_parameters = cursor.executions[1]
    assert "insert into ihv_archive.deliveries" in delivery_sql
    assert delivery_parameters == (event_id, list(SINKS))


def test_receipt_repository_keeps_gateway_retransmissions_as_separate_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Insert each gateway frame as its own row, so a retransmission is not merged away."""

    cursor = _Cursor()
    _use_cursor(monkeypatch, cursor)
    repository = ArchiveReceiptRepository("archive-dsn")
    event = GatewayEvent(
        topic_prefix="us915_0",
        gateway_id="aabbccddeeff0011",
        event_type="up",
        topic="us915_0/gateway/aabbccddeeff0011/event/up",
        raw_payload=b"protobuf",
        payload_sha256="b" * 64,
    )

    repository.record_gateway_event(
        event,
        message_id=42,
        qos=1,
        retain=False,
        duplicate=True,
    )

    assert len(cursor.executions) == 1
    statement, parameters = cursor.executions[0]
    assert "insert into ihv_archive.gateway_frames" in statement
    assert "on conflict" not in statement.lower()
    assert isinstance(parameters, tuple)
    assert parameters[-4:] == (42, 1, False, True)


def test_delivery_repository_sanitizes_retry_failures_in_one_transaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Strip newlines from the failure text and update the delivery and attempt together."""

    cursor = _Cursor()
    dsns = _use_cursor(monkeypatch, cursor)
    repository = ArchiveDeliveryRepository("archive-dsn")
    item = SimpleNamespace(
        attempt_count=2,
        deduplication_id=uuid4(),
        sink="thingsboard",
        attempt_id=17,
    )

    repository.mark_failed(
        cast(Any, item),
        "transport\r\nfailed",
        http_status=503,
    )

    assert dsns == ["archive-dsn"]
    assert len(cursor.executions) == 2
    delivery_parameters = cursor.executions[0][1]
    attempt_parameters = cursor.executions[1][1]
    assert isinstance(delivery_parameters, tuple)
    assert delivery_parameters[:5] == ("pending", False, 4, 503, "transport  failed")
    assert attempt_parameters == (503, "transport  failed", 17)


def test_delivery_repository_caps_retry_delay_at_backlog_age_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cap the retry delay at the backlog age limit, however many attempts have failed."""

    cursor = _Cursor()
    _use_cursor(monkeypatch, cursor)
    repository = ArchiveDeliveryRepository("archive-dsn")
    item = SimpleNamespace(
        attempt_count=12,
        deduplication_id=uuid4(),
        sink="postgres_http",
        attempt_id=18,
    )

    repository.mark_failed(cast(Any, item), "upstream unavailable", http_status=503)

    delivery_parameters = cursor.executions[0][1]
    assert isinstance(delivery_parameters, tuple)
    assert delivery_parameters[2] == delivery_repository.MAX_RETRY_DELAY_SECONDS == 300


def test_delivery_repository_rejects_invalid_leases_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject an invalid limit, lease, or sink before it opens a database connection."""

    def unexpected_connection(_dsn: str) -> None:
        raise AssertionError("invalid lease reached PostgreSQL")

    monkeypatch.setattr(
        postgres_connection,
        "open_postgres_connection",
        unexpected_connection,
    )
    repository = ArchiveDeliveryRepository("archive-dsn")

    with pytest.raises(ValueError, match="limit"):
        repository.claim_deliveries(0, 60)
    with pytest.raises(ValueError, match="lease seconds"):
        repository.claim_deliveries(1, 0)
    with pytest.raises(ValueError, match="supported subset"):
        repository.claim_deliveries(1, 60, sinks=("unknown",))
