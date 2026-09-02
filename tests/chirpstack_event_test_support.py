"""Shared ChirpStack event-stream fakes for direct owner tests."""

from __future__ import annotations

import json


class FakeEvent:
    """Provide the two fields consumed from a ChirpStack event log item."""

    def __init__(self, description: str, body: dict[str, object]) -> None:
        self.description = description
        self.body = json.dumps(body)


class FakeEventStream(list[FakeEvent]):
    """Track stream cancellation after deterministic event playback."""

    cancelled = False

    def cancel(self) -> None:
        """Record the expected bounded stream cleanup."""
        self.cancelled = True


class FakeChirpStackEventClient:
    """Return one deterministic event stream for bounded client captures.

    Attributes:
        events: Event stream returned to the code under test.
        expected_timeout: Exact bounded-capture timeout required from callers.
        queue_items: Queue count returned before or after event playback.
    """

    def __init__(
        self,
        events: FakeEventStream,
        *,
        expected_timeout: float,
        queue_items: int = 0,
    ) -> None:
        """Configure deterministic event playback and queue state.

        Args:
            events: Event stream returned to the code under test.
            expected_timeout: Exact timeout required from stream requests.
            queue_items: Queue count returned by ``queue_count``.
        """

        self.events = events
        self.expected_timeout = expected_timeout
        self.queue_items = queue_items

    def stream_device_events(
        self,
        _dev_eui: str,
        *,
        timeout: float,
    ) -> FakeEventStream:
        """Validate the capture timeout and return the configured event stream.

        Args:
            _dev_eui: Device identity requested by the code under test.
            timeout: Bounded event-stream timeout.

        Returns:
            Configured deterministic event stream.
        """

        assert timeout == self.expected_timeout
        return self.events

    def queue_count(self, _dev_eui: str) -> int:
        """Return the configured queue count for one device.

        Args:
            _dev_eui: Device identity requested by the code under test.

        Returns:
            Configured queue item count.
        """

        return self.queue_items


__all__ = ["FakeChirpStackEventClient", "FakeEvent", "FakeEventStream"]
