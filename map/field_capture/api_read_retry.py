"""Run a Field Capture GET request again after its database connection drops.

The API keeps one process database connection. A primary restart or a network drop can close
that connection while it is idle. The connection then reports itself open until a query fails
on it. The repository opens a new connection at the next access, but the request that found
the drop has already failed. A GET request only reads, so it can run again.
"""

from __future__ import annotations

import logging

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from map.postgres.postgres_runtime import ReconnectablePostgresRepository

_LOGGER = logging.getLogger(__name__)


class ReadRetryAfterConnectionDrop:
    """Run a failed GET request again when its process database connection dropped.

    The connection state, not the exception class, selects this. A statement timeout leaves
    the connection open, so a timeout alone does not send the same query to the primary two
    times. Other methods can write, and a dropped commit can leave the result of a write
    unknown, so they do not run again. A request whose response started does not run again. A
    request runs again only one time.

    Attributes:
        app: Downstream ASGI application.
        repository: Repository that owns the process database connection.
    """

    def __init__(self, app: ASGIApp, *, repository: ReconnectablePostgresRepository) -> None:
        """Wrap one ASGI application.

        Args:
            app: Downstream ASGI application.
            repository: Repository that owns the process database connection.
        """

        self.app = app
        self.repository = repository

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Serve one request, and run a GET request again after a connection drop.

        The request ran on a dropped connection when the connection generation of the
        repository changed while the request ran. This is true when that connection is now
        closed, and also when another request already replaced it.

        Args:
            scope: ASGI connection scope.
            receive: ASGI channel for request messages.
            send: ASGI channel for response messages.

        Raises:
            Exception: The failure of a request that does not run again.
        """

        if scope["type"] != "http" or scope["method"] != "GET":
            await self.app(scope, receive, send)
            return
        generation = self.repository.connection_generation()
        received: list[Message] = []
        started = False

        async def receive_and_keep() -> Message:
            """Receive one request message and keep it for a second run."""

            message = await receive()
            received.append(message)
            return message

        async def send_and_track(message: Message) -> None:
            """Send one response message and record when the response starts."""

            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive_and_keep, send_and_track)
            return
        except Exception as error:
            if started or self.repository.connection_generation() == generation:
                raise
            _LOGGER.warning(
                "Running GET %s again after its database connection dropped: %r",
                scope["path"],
                _root_cause(error),
            )

        async def receive_again() -> Message:
            """Give the kept request messages first, then receive new ones."""

            return received.pop(0) if received else await receive()

        await self.app(scope, receive_again, send)


def _root_cause(error: BaseException) -> BaseException:
    """Return the root of an exception chain, which tells why the connection dropped.

    psycopg2 raises ``InterfaceError`` when a transaction exit tries a rollback on a closed
    connection. That error hides the ``OperationalError`` that closed the connection.

    Args:
        error: Exception that the request raised.

    Returns:
        The root exception of the chain, or ``error`` itself when nothing caused it.
    """

    cause = error.__cause__ or error.__context__
    while cause is not None:
        error, cause = cause, cause.__cause__ or cause.__context__
    return error


__all__ = ["ReadRetryAfterConnectionDrop"]
