"""Shared recording psycopg module doubles for map repository tests."""

from __future__ import annotations

from dataclasses import dataclass, field
import sys
from types import SimpleNamespace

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


__all__ = ["RecordingPsycopgModules", "install_recording_psycopg_modules"]
