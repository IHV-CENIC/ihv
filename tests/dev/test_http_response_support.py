"""Verify the shared in-memory response that replaces ``urllib.request.urlopen`` in tests."""

from __future__ import annotations

from email.message import Message

import pytest

from tests.support.http_response_support import FakeHTTPResponse


def test_default_response_is_an_empty_200_without_headers() -> None:
    """Answer with no body, status 200, and an empty header set when given nothing."""

    response = FakeHTTPResponse()

    assert response.read() == b""
    assert response.status == 200
    assert list(response.headers.items()) == []


def test_header_lookups_ignore_case_like_a_urllib_response() -> None:
    """Find a header under any spelling and return ``None`` for a missing name."""

    response = FakeHTTPResponse(b"{}", 201, {"Content-Type": "application/json"})

    assert response.status == 201
    assert response.headers["content-type"] == "application/json"
    assert response.headers.get("CONTENT-TYPE") == "application/json"
    assert response.headers.get("X-Missing") is None


def test_repeated_message_headers_keep_every_value_in_order() -> None:
    """Keep each value of a header name that a ``Message`` repeats."""

    headers = Message()
    headers["Link"] = "<https://example.test/2>; rel=next"
    headers["Link"] = "<https://example.test/9>; rel=last"

    response = FakeHTTPResponse(headers=headers)

    assert response.headers.get_all("link") == [
        "<https://example.test/2>; rel=next",
        "<https://example.test/9>; rel=last",
    ]


def test_each_response_owns_its_header_set() -> None:
    """Give each response its own headers so one test edit cannot leak into the next."""

    first = FakeHTTPResponse()
    first.headers["X-Edited"] = "yes"

    assert FakeHTTPResponse().headers.get("X-Edited") is None


def test_from_json_encodes_the_payload_as_utf8_json_with_status_and_headers() -> None:
    """Encode the payload with the default ``json.dumps`` separators and ASCII escapes."""

    response = FakeHTTPResponse.from_json(
        {"name": "Café", "rows": [1, None]}, 202, {"ETag": '"v1"'}
    )

    assert response.read() == b'{"name": "Caf\\u00e9", "rows": [1, null]}'
    assert response.status == 202
    assert response.headers["etag"] == '"v1"'


def test_read_and_readinto_consume_the_body_in_order() -> None:
    """Return the body in parts, as a caller that reads a stream in chunks expects."""

    response = FakeHTTPResponse(b"abcdef")
    buffer = bytearray(3)

    assert response.read(2) == b"ab"
    assert response.readinto(buffer) == 3
    assert bytes(buffer) == b"cde"
    assert response.read() == b"f"
    assert response.read() == b""


def test_leaving_the_with_block_closes_the_response() -> None:
    """Return the same response from ``with`` and close it when the block ends."""

    response = FakeHTTPResponse(b"payload")

    with response as opened:
        assert opened is response
        assert opened.read() == b"payload"

    assert response.closed
    with pytest.raises(ValueError):
        response.read()
