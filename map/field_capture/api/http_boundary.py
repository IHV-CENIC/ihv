"""Define shared HTTP-boundary contracts for Field Capture route owners."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Callable

from fastapi import HTTPException, status

from map.field_capture.auth import BetterAuthIdentity
from map.field_capture.persistence.ownership import (
    FieldCaptureNotFoundError,
    FieldCaptureRevisionConflictError,
)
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


@contextmanager
def translate_domain_errors(*, upload_status: int | None = None) -> Iterator[None]:
    """Map domain failures inside one explicitly guarded HTTP operation.

    Args:
        upload_status: Route-specific HTTP status for upload validation failures. When absent,
            those failures propagate unchanged.

    Yields:
        Control to the guarded operation.

    Raises:
        HTTPException: Stable 404 for inaccessible records, 409 for revision conflicts, or
            the selected upload status.
            The original domain error remains the exception cause.
    """

    try:
        yield
    except FieldCaptureNotFoundError as exc:
        raise not_found() from exc
    except FieldCaptureRevisionConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except UploadValidationError as exc:
        if upload_status is None:
            raise
        raise HTTPException(status_code=upload_status, detail=str(exc)) from exc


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

    with translate_domain_errors(upload_status=status.HTTP_409_CONFLICT):
        url = issue_download()
    return {"download_url": url}


__all__ = [
    "IdentityDependency",
    "media_download_response",
    "not_found",
    "translate_domain_errors",
]
