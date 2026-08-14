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


__all__ = ["FakeEvent", "FakeEventStream"]
