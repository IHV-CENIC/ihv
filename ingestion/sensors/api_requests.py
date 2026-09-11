"""Enforce sensor API authorization and bounded JSON request bodies."""

from __future__ import annotations

import json
import secrets
from typing import Any

from fastapi import HTTPException, Request, status


def require_authorization(authorization: str | None, token: str) -> None:
    """Require the exact integration bearer token.

    The comparison is constant time, so a rejected request does not reveal how much
    of the token was correct.

    Args:
        authorization: Authorization header value, or None when absent.
        token: Configured integration token.

    Raises:
        HTTPException: 401 when the header is absent or does not match.
    """

    expected = f"Bearer {token}"
    if authorization is None or not secrets.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="valid integration bearer token required",
        )


async def json_body(request: Request, maximum_bytes: int) -> dict[str, Any]:
    """Read one bounded JSON object from the request body.

    An announced length over the bound is rejected before the body is read, and the
    body itself is measured again, because the announced length can be wrong.

    Args:
        request: Incoming request.
        maximum_bytes: Largest accepted body size.

    Returns:
        The decoded JSON object.

    Raises:
        HTTPException: 413 when the body is too large, and 400 when the content
            length, the encoding, or the JSON shape is unusable.
    """

    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            announced_length = int(content_length)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid content length") from exc
        if announced_length > maximum_bytes:
            raise HTTPException(status_code=413, detail="event body is too large")
    body = await request.body()
    if len(body) > maximum_bytes:
        raise HTTPException(status_code=413, detail="event body is too large")
    try:
        payload: Any = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="event body must be JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="event body must be an object")
    return payload


__all__ = ["json_body", "require_authorization"]
