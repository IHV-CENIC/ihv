"""Shared recording psycopg2 doubles for repository tests."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
import sys
from types import SimpleNamespace
from typing import Any

import pytest


@dataclass
class RecordingPsycopgModules:
    """Sequence fake connections while recording connect and UUID-adapter calls.

    Attributes:
        connections: Remaining connections returned in order by :meth:`connect`.
        connect_calls: Keyword arguments retained for each connection request.
        register_calls: Connections or cursors supplied for UUID registration.
    """

    connections: list[object]
    connect_calls: list[dict[str, object]] = field(default_factory=list, init=False)
    register_calls: list[object] = field(default_factory=list, init=False)

    def connect(self, **kwargs: object) -> object:
        """Record one psycopg connection request and return the next fixture connection.

        Args:
            **kwargs: Connection options supplied to ``psycopg2.connect``.

        Returns:
            Next connection configured for this harness.

        Raises:
            IndexError: If the code under test opens more connections than configured.
        """

        self.connect_calls.append(dict(kwargs))
        return self.connections.pop(0)

    def register_uuid(self, *, conn_or_curs: object) -> None:
        """Record one psycopg UUID-adapter registration target.

        Args:
            conn_or_curs: Connection or cursor supplied to ``register_uuid``.
        """

        self.register_calls.append(conn_or_curs)


def install_recording_psycopg_modules(
    monkeypatch: pytest.MonkeyPatch,
    *connections: object,
) -> RecordingPsycopgModules:
    """Install recording ``psycopg2`` and ``psycopg2.extras`` module doubles.

    Args:
        monkeypatch: Pytest module-patching fixture for the current test.
        *connections: Connections returned in order by the fake driver's ``connect`` call.

    Returns:
        Harness exposing the captured connection and UUID-registration calls.
    """

    harness = RecordingPsycopgModules(list(connections))
    monkeypatch.setitem(
        sys.modules,
        "psycopg2",
        SimpleNamespace(connect=harness.connect),
    )
    monkeypatch.setitem(
        sys.modules,
        "psycopg2.extras",
        SimpleNamespace(register_uuid=harness.register_uuid),
    )
    return harness


class RecordingCursor:
    """Run statements for one :class:`RecordingConnection` and answer its staged fetches.

    Attributes:
        connection: Connection whose statement log and staged results this cursor uses.
    """

    def __init__(self, connection: RecordingConnection) -> None:
        """Bind the cursor to the connection that holds the log and the staged results.

        Args:
            connection: Connection whose log and queues this cursor uses.
        """

        self.connection = connection

    def __enter__(self) -> RecordingCursor:
        """Return this cursor for a ``with connection.cursor()`` block."""

        return self

    def __exit__(self, *_exc_info: object) -> None:
        """Leave the block without suppressing an error."""

    def execute(self, query: str, parameters: object = None) -> None:
        """Append one statement and its parameters to the connection log.

        Args:
            query: SQL text that the code under test runs.
            parameters: Bound parameters, or ``None`` when the statement has none.
        """

        self.connection.executed.append((query, parameters))

    def fetchone(self) -> Any:
        """Return the next staged row, or ``None`` when no staged row remains."""

        results = self.connection.fetchone_results
        return results.pop(0) if results else None

    def fetchall(self) -> list[Any]:
        """Return the next staged row list, or ``[]`` when no staged list remains."""

        results = self.connection.fetchall_results
        return results.pop(0) if results else []


class RecordingConnection:
    """Answer psycopg2 ``with connection, connection.cursor()`` blocks from staged results.

    Every cursor writes to one statement log, so a test reads one ordered list. ``fetchone``
    and ``fetchall`` each take the next result from their own queue. When a queue is empty,
    they return ``None`` and ``[]``, as psycopg2 does when a query matches no rows. A test
    calls ``assert_drained`` last, so a staged result that the code never fetches fails it.

    Attributes:
        executed: ``(query, parameters)`` for each statement, in the order it ran.
        fetchone_results: Rows that ``fetchone`` returns next.
        fetchall_results: Row lists that ``fetchall`` returns next.
        transaction_exits: Number of ``with connection`` blocks that ended.
    """

    def __init__(
        self,
        *,
        fetchone_results: Iterable[Any] = (),
        fetchall_results: Iterable[Iterable[Any]] = (),
    ) -> None:
        """Stage the results that later fetches return.

        Args:
            fetchone_results: Rows for successive ``fetchone`` calls.
            fetchall_results: Row lists for successive ``fetchall`` calls.
        """

        self.executed: list[tuple[str, object]] = []
        self.fetchone_results: list[Any] = list(fetchone_results)
        self.fetchall_results: list[list[Any]] = [list(rows) for rows in fetchall_results]
        self.transaction_exits = 0

    def __enter__(self) -> RecordingConnection:
        """Return this connection for a ``with connection`` transaction block."""

        return self

    def __exit__(self, *_exc_info: object) -> None:
        """Count the ended transaction block without suppressing an error."""

        self.transaction_exits += 1

    def cursor(self) -> RecordingCursor:
        """Return a new cursor that writes to this connection's log."""

        return RecordingCursor(self)

    def assert_drained(self) -> None:
        """Fail when the code under test did not fetch every staged result.

        Raises:
            AssertionError: If either fetch queue still holds a staged result.
        """

        if self.fetchone_results or self.fetchall_results:
            raise AssertionError(
                "staged results were never fetched: "
                f"fetchone={self.fetchone_results!r}, fetchall={self.fetchall_results!r}"
            )


__all__ = [
    "RecordingConnection",
    "RecordingCursor",
    "RecordingPsycopgModules",
    "install_recording_psycopg_modules",
]
