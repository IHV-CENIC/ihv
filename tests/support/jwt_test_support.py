"""Build credential-free JSON Web Tokens shared by authentication tests."""

from __future__ import annotations

import base64
from collections.abc import Mapping
import json


def unsigned_jwt(claims: Mapping[str, object]) -> str:
    """Return a compact unsigned JWT-shaped token carrying supplied claims.

    Args:
        claims: JSON-serializable claims for the token payload segment.

    Returns:
        Header, claims, and empty signature segments without base64 padding.
    """

    return f"{_json_segment({'alg': 'none'})}.{_json_segment(claims)}."


def _json_segment(value: Mapping[str, object]) -> str:
    """Encode one compact JSON mapping as an unpadded URL-safe base64 segment."""

    payload = json.dumps(value, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


__all__ = ["unsigned_jwt"]
