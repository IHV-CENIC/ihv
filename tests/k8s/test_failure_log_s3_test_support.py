"""Check the fake S3 endpoint that failure-log transport tests share."""

from __future__ import annotations

from urllib.error import URLError
from urllib.request import Request, urlopen

import pytest

from tests.support.failure_log_s3_test_support import recording_s3_puts


def test_recording_s3_puts_keeps_each_signed_body_by_path() -> None:
    """Keep each signed PUT body under its path, and refuse a PUT with no signature."""

    with recording_s3_puts() as (endpoint, uploads):
        signed = Request(
            f"{endpoint}/bucket/key",
            data=b"body",
            method="PUT",
            headers={"Authorization": "AWS4-HMAC-SHA256 Credential=fixture"},
        )
        with urlopen(signed, timeout=2) as response:
            assert response.status == 200
        # The handler's failed assertion drops the connection before any answer. A hang
        # while waiting for that answer raises a bare TimeoutError, which fails this check.
        with pytest.raises((ConnectionError, URLError)):
            urlopen(Request(f"{endpoint}/bucket/other", data=b"x", method="PUT"), timeout=2)

    assert uploads == {"/bucket/key": b"body"}
