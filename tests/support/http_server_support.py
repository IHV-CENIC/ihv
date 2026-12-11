"""Serve a local test server on a daemon thread for one block."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from socketserver import BaseServer
from threading import Thread
from typing import TypeVar

ServerT = TypeVar("ServerT", bound=BaseServer)


@contextmanager
def serving(server: ServerT) -> Iterator[ServerT]:
    """Serve requests until the block exits, then stop, close, and join.

    The caller builds the server, so it picks the handler, the server class, and any TLS
    wrapping of the socket. Shutdown runs even when the block raises.

    Args:
        server: A bound server, usually ``ThreadingHTTPServer(("127.0.0.1", 0), Handler)``.

    Yields:
        The same server, so the block can read ``server_port``.

    Raises:
        AssertionError: If the block succeeded but the serving thread is still alive 5
            seconds after shutdown. A failing block keeps its own exception.
    """

    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    assert not thread.is_alive(), "The test server thread did not stop."
