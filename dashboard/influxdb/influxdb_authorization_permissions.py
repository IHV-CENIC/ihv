"""Match bucket-scoped permissions in decoded InfluxDB authorizations."""

from __future__ import annotations

from typing import Any


def has_bucket_permission(
    authorization: dict[str, Any],
    *,
    action: str,
    bucket_id: str,
    exact: bool = False,
) -> bool:
    """Return whether an authorization grants the requested bucket permission.

    Args:
        authorization: Decoded InfluxDB authorization payload.
        action: Required permission action, such as ``"read"`` or ``"write"``.
        bucket_id: Exact bucket identifier required by the caller.
        exact: Require the authorization to contain only the matching permission.

    Returns:
        ``True`` when the requested bucket permission is present and, when ``exact`` is true,
        is the authorization's only permission.
    """

    permissions = authorization.get("permissions")
    if not isinstance(permissions, list) or (exact and len(permissions) != 1):
        return False
    return any(
        isinstance(permission, dict)
        and permission.get("action") == action
        and isinstance(permission.get("resource"), dict)
        and permission["resource"].get("type") == "buckets"
        and permission["resource"].get("id") == bucket_id
        for permission in permissions
    )


__all__ = ["has_bucket_permission"]
