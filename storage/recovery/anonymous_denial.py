"""Require S3 to refuse an anonymous request for a private recovery object.

A backup publishes its receipt only after an anonymous ``HEAD`` request gets HTTP 403. Each
backup module calls this one check, so all of them retry the same temporary faults.
"""

from __future__ import annotations

import socket
import ssl
import time
import urllib.error
import urllib.request


ATTEMPTS = 4
# A busy gateway can let a TLS handshake time out, end it early, or reset the connection.
# The next connection often passes, and each attempt still needs HTTP 403.
_TEMPORARY_FAULTS = (TimeoutError, ssl.SSLEOFError, ConnectionResetError)


def _is_temporary(reason: object) -> bool:
    """Return whether a network fault can clear before the next attempt."""
    if isinstance(reason, socket.gaierror):
        return reason.errno == socket.EAI_AGAIN
    return isinstance(reason, _TEMPORARY_FAULTS)


def require_anonymous_denial(url: str) -> None:
    """Require HTTP 403 for an anonymous ``HEAD`` request.

    HTTP 503, a temporary DNS answer, a TLS handshake timeout or EOF, and a reset connection
    get another attempt after 1, 2, and then 4 seconds.

    Args:
        url: Object URL with no credentials.

    Raises:
        ValueError: If the request succeeds, or if its last answer is not HTTP 403.
        urllib.error.URLError: If a permanent network fault occurs, or a temporary fault
            continues for all attempts.
        OSError: If a timeout, TLS EOF, or reset occurs while the last reply is read.
    """
    for attempt in range(ATTEMPTS):
        last = attempt == ATTEMPTS - 1
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, method="HEAD"), timeout=10
            ):
                raise ValueError("S3 permits anonymous access to a private recovery object")
        except urllib.error.HTTPError as error:
            error.close()
            if error.code == 403:
                return
            if error.code != 503 or last:
                raise ValueError(
                    f"S3 anonymous denial is unverified (HTTP {error.code})"
                ) from error
        except urllib.error.URLError as error:
            if last or not _is_temporary(error.reason):
                raise
        except _TEMPORARY_FAULTS:
            if last:
                raise
        time.sleep(2**attempt)
    raise ValueError("S3 anonymous denial is unverified (no attempt)")
