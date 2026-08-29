"""Define shared HTTP-boundary contracts for Field Capture route owners."""

from __future__ import annotations

from typing import Callable

from fastapi import HTTPException, status

from map.field_capture.auth import BetterAuthIdentity
from map.field_capture.persistence import FieldCaptureNotFoundError
from map.field_capture.storage import UploadValidationError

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


def media_download_response(issue_download: Callable[[], str]) -> dict[str, str]:
    """Issue one authorized media URL through the shared playback HTTP contract.

    Access selection remains with the authenticated or public route and media-service entry
    point passed by the caller. This boundary only maps their common domain failures and
    response shape.

    Args:
        issue_download: Deferred private-owner or public-event playback operation.

    Returns:
        API response containing the short-lived download URL.

    Raises:
        HTTPException: With the stable non-enumerating 404 for inaccessible media, or 409 when
            its upload is incomplete.
    """

    try:
        url = issue_download()
    except FieldCaptureNotFoundError as exc:
        raise not_found() from exc
    except UploadValidationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return {"download_url": url}


__all__ = ["IdentityDependency", "media_download_response", "not_found"]
