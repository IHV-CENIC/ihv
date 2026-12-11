"""Recognize the Central S3 redirects that a recovery command may repeat.

Under load, the NRP Central S3 proxy can answer a request with HTTP 302 and a ``Location``
equal to the request URL. The request did not run, so a read can be sent again. A create-only
PUT (``If-None-Match: *``) can be sent again even when the 302 has no ``Location``, because a
second attempt cannot replace an object that the first one wrote. A redirected delete has an
unknown outcome, so it is never repeated here.

Botocore gives a 302 to its S3 region redirector, which can follow it or send an extra
HeadBucket. Each recovery command registers its own ``needs-retry.s3`` handler that uses these
checks instead. The handler keeps the command's policy: which reads it repeats, whether it
repeats create-only PUTs, what it does after the last attempt, and how it reports a
redirected delete.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any
from urllib.parse import urlsplit

CENTRAL_HOST = "s3-central.nrp-nautilus.io"
SELF_REDIRECT_ATTEMPTS = 3


def is_central_request(request_dict: dict[str, Any]) -> bool:
    """Return whether the request goes to Central over HTTPS on the default port.

    Args:
        request_dict: Botocore request dictionary with its ``url``.

    Returns:
        True for ``https://s3-central.nrp-nautilus.io`` with no user name and port 443 or none.
    """

    target = urlsplit(request_dict["url"])
    return (
        target.scheme == "https"
        and target.hostname == CENTRAL_HOST
        and target.port in {None, 443}
        and target.username is None
    )


def is_read(operation: Any, request_dict: dict[str, Any], reads: Collection[str]) -> bool:
    """Return whether the request is a GET or HEAD for one of the named operations.

    Args:
        operation: Botocore operation model with its ``name``.
        request_dict: Botocore request dictionary with its ``method``.
        reads: Operation names that the caller repeats, for example ``"HeadObject"``.

    Returns:
        True when the operation is in ``reads`` and the method is GET or HEAD.
    """

    return operation.name in reads and request_dict["method"] in {"GET", "HEAD"}


def is_create_only_put(operation: Any, request_dict: dict[str, Any]) -> bool:
    """Return whether the request is a PutObject that cannot replace an existing object.

    Args:
        operation: Botocore operation model with its ``name``.
        request_dict: Botocore request dictionary with its ``method`` and ``headers``.

    Returns:
        True for a PUT with ``If-None-Match: *``.
    """

    return (
        operation.name == "PutObject"
        and request_dict["method"] == "PUT"
        and request_dict["headers"].get("If-None-Match") == "*"
    )


def repeatable_redirect(
    response: Any,
    operation: Any,
    request_dict: dict[str, Any],
    *,
    reads: Collection[str],
    create_only_puts: bool = False,
) -> bool:
    """Return whether a Central 302 is safe to send again.

    Args:
        response: Botocore ``(http_response, parsed)`` pair. It must not be ``None``.
        operation: Botocore operation model with its ``name``.
        request_dict: Botocore request dictionary.
        reads: Read operations that the caller repeats after a same-URL 302.
        create_only_puts: Also repeat a create-only PUT after a same-URL 302 or a 302 with no
            ``Location``.

    Returns:
        True for a Central 302 that redirects a listed read to its own URL, or a create-only
        PUT to its own URL or nowhere when ``create_only_puts`` is set.
    """

    if response[0].status_code != 302 or not is_central_request(request_dict):
        return False
    location = response[0].headers.get("location")
    same_target = location == request_dict["url"]
    if same_target and is_read(operation, request_dict, reads):
        return True
    return (
        create_only_puts
        and (same_target or not location)
        and is_create_only_put(operation, request_dict)
    )


def is_delete_self_redirect(
    response: Any, operation: Any, request_dict: dict[str, Any]
) -> bool:
    """Return whether Central redirected a DeleteObject to its own URL.

    Args:
        response: Botocore ``(http_response, parsed)`` pair. It must not be ``None``.
        operation: Botocore operation model with its ``name``.
        request_dict: Botocore request dictionary.

    Returns:
        True for a same-URL Central 302 on a DELETE. The delete may or may not have run.
    """

    return (
        response[0].status_code == 302
        and is_central_request(request_dict)
        and response[0].headers.get("location") == request_dict["url"]
        and operation.name == "DeleteObject"
        and request_dict["method"] == "DELETE"
    )


def prepare_repeat(request_dict: dict[str, Any], attempts: int) -> float | None:
    """Mark a repeatable request and return the wait before its next attempt.

    Botocore runs every ``needs-retry`` handler, and its region redirector runs after the
    command's handler. The ``s3_redirect`` context mark stops the redirector from following
    this 302 or sending a HeadBucket. The mark is set on the last attempt too, so a handler
    that then returns ``False`` leaves the 302 to the SDK.

    Args:
        request_dict: Botocore request dictionary. Its ``context`` gets the mark.
        attempts: Attempts made so far, starting at 1.

    Returns:
        Seconds to wait before the next attempt, or ``None`` after the last of
        ``SELF_REDIRECT_ATTEMPTS`` attempts.
    """

    request_dict.setdefault("context", {}).setdefault("s3_redirect", {})["redirected"] = True
    return None if attempts >= SELF_REDIRECT_ATTEMPTS else 0.25 * attempts
