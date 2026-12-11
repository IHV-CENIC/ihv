"""Provide one in-memory response for tests that replace ``urllib.request.urlopen``."""

from __future__ import annotations

import json
from collections.abc import Mapping
from email.message import Message
from io import BytesIO


class FakeHTTPResponse(BytesIO):
    """Answer one ``urlopen`` call with a body, a status, and headers.

    The response reads like ``http.client.HTTPResponse``: ``read`` and ``readinto`` consume
    the body, and leaving its ``with`` block closes it. Build a new response for each call.

    Attributes:
        status: HTTP status code.
        headers: Response headers. Lookups ignore case, as in a real urllib response.
    """

    def __init__(
        self,
        body: bytes = b"",
        status: int = 200,
        headers: Mapping[str, str] | Message | None = None,
    ) -> None:
        """Hold the body, status, and headers of one response.

        Args:
            body: Bytes that ``read`` returns.
            status: HTTP status code.
            headers: Optional header names and values. Repeated names in a ``Message`` stay.
        """

        super().__init__(body)
        self.status = status
        self.headers = Message()
        for name, value in (headers or {}).items():
            self.headers[name] = value

    @classmethod
    def from_json(
        cls,
        payload: object,
        status: int = 200,
        headers: Mapping[str, str] | Message | None = None,
    ) -> FakeHTTPResponse:
        """Return a response whose body is ``payload`` as UTF-8 JSON.

        Args:
            payload: Value that ``json.dumps`` encodes with its default separators.
            status: HTTP status code.
            headers: Optional header names and values.

        Returns:
            The new response.
        """

        return cls(json.dumps(payload).encode("utf-8"), status, headers)
