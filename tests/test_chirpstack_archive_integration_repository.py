"""Local-archive integration persistence regressions."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any
from uuid import uuid4

import pytest

from dashboard.chirpstack.local_archive import postgres_connection
from dashboard.chirpstack.local_archive.integration_repository import (
    ArchiveIntegrationRepository,
)


class _Cursor:
    """Return staged rows and record every statement the repository runs."""

    def __init__(
        self,
        rows: Iterable[tuple[Any, ...]] = (),
        *,
        fetched: tuple[Any, ...] | None = None,
        rowcount: int = 0,
    ) -> None:
        self.rows = list(rows)
        self.fetched = fetched
        self.rowcount = rowcount
        self.executions: list[tuple[str, object | None]] = []

    def __enter__(self) -> "_Cursor":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, statement: str, parameters: object | None = None) -> None:
        self.executions.append((statement, parameters))

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.fetched

    def __iter__(self) -> Iterator[tuple[Any, ...]]:
        return iter(self.rows)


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


def _connection_queue(
    monkeypatch: pytest.MonkeyPatch,
    connections: Iterable[_Connection],
) -> list[str]:
    """Serve the given connections in order and record each DSN the caller opens."""

    queued = iter(connections)
    dsns: list[str] = []

    def open_connection(dsn: str) -> _Connection:
        dsns.append(dsn)
        return next(queued)

    monkeypatch.setattr(postgres_connection, "open_postgres_connection", open_connection)
    return dsns


def test_snapshot_integrations_reads_core_and_merges_one_archive_device(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read each device's integrations from core and write one merged archive row."""

    application_id = uuid4()
    core_cursor = _Cursor(
        [
            (
                "A8404111F05C5EF9",
                application_id,
                {"ThingsBoardAccessToken": 123},
                "THINGS_BOARD",
                {"configuration": {"server": "https://thingsboard.example"}},
            ),
            (
                "A8404111F05C5EF9",
                application_id,
                {"ThingsBoardAccessToken": 123},
                "HTTP",
                {"endpoint": "https://map.example"},
            ),
        ]
    )
    archive_cursor = _Cursor()
    dsns = _connection_queue(
        monkeypatch,
        [_Connection(core_cursor), _Connection(archive_cursor)],
    )
    repository = ArchiveIntegrationRepository("archive-dsn", "core-dsn")

    refreshed = repository.snapshot_integrations(dev_eui="a8404111f05c5ef9")

    assert refreshed == 1
    assert dsns == ["core-dsn", "archive-dsn"]
    assert core_cursor.executions[0][1] == (
        "a8404111f05c5ef9",
        "a8404111f05c5ef9",
    )
    statement, parameters = archive_cursor.executions[0]
    assert "on conflict (dev_eui) do update" in statement
    assert isinstance(parameters, tuple)
    assert parameters[:2] == ("a8404111f05c5ef9", application_id)
    assert parameters[2].adapted == {"ThingsBoardAccessToken": "123"}
    assert parameters[3].adapted == {
        "THINGS_BOARD": {"server": "https://thingsboard.example"},
        "HTTP": {"endpoint": "https://map.example"},
    }


def test_delete_direct_integrations_fails_closed_on_inventory_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Count the rows first and refuse the delete when the inventory no longer matches."""

    cursor = _Cursor(fetched=(3,))
    _connection_queue(monkeypatch, [_Connection(cursor)])
    repository = ArchiveIntegrationRepository("archive-dsn", "core-dsn")

    with pytest.raises(ValueError, match="expected 2, found 3"):
        repository.delete_direct_integrations(("Http", "InfluxDb"), expected_rows=2)

    assert len(cursor.executions) == 1
    assert "select count" in cursor.executions[0][0]


def test_restore_direct_integrations_reads_backup_before_core_upsert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read the archive backup before it upserts each integration back into core."""

    cutover_id = uuid4()
    application_id = uuid4()
    archive_cursor = _Cursor(
        [(application_id, "Http", "created", "updated", {"endpoint": "https://map"})]
    )
    core_cursor = _Cursor()
    dsns = _connection_queue(
        monkeypatch,
        [_Connection(archive_cursor), _Connection(core_cursor)],
    )
    repository = ArchiveIntegrationRepository("archive-dsn", "core-dsn")

    restored = repository.restore_direct_integrations(cutover_id=cutover_id)

    assert restored == 1
    assert dsns == ["archive-dsn", "core-dsn"]
    assert archive_cursor.executions[0][1] == (cutover_id,)
    statement, parameters = core_cursor.executions[0]
    assert "on conflict (application_id, kind) do update" in statement
    assert isinstance(parameters, tuple)
    assert parameters[:4] == (application_id, "Http", "created", "updated")
    assert parameters[4].adapted == {"endpoint": "https://map"}
