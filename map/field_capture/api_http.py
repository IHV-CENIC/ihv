"""Define shared HTTP-boundary contracts for Field Capture route owners."""

from __future__ import annotations

from typing import Callable

from fastapi import HTTPException, status

from map.field_capture.auth import BetterAuthIdentity

IdentityDependency = Callable[..., BetterAuthIdentity]


def not_found() -> HTTPException:
    """Return the API's non-enumerating response for inaccessible records.

    Returns:
        A fresh HTTP 404 exception with the stable Field Capture error detail.
    """

    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="field-capture record not found",
    )


__all__ = ["IdentityDependency", "not_found"]
