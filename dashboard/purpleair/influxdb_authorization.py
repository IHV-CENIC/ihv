"""Provision the least-privilege InfluxDB write token for PurpleAir collection."""

from __future__ import annotations

from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode

from dashboard.influxdb.influxdb_api import api_get_json, api_json_request
from dashboard.influxdb.influxdb_auth import InfluxRequestContext


AUTHORIZATION_DESCRIPTION = "IHV PurpleAir collector"


def _has_bucket_write_permission(authorization: dict[str, Any], bucket_id: str) -> bool:
    """Return whether an authorization can write to exactly the target bucket.

    Args:
        authorization: Decoded InfluxDB authorization payload.
        bucket_id: Exact bucket identifier required by the PurpleAir collector.

    Returns:
        ``True`` when the payload contains the required bucket-scoped write permission.
    """

    permissions = authorization.get("permissions")
    if not isinstance(permissions, list):
        return False
    for permission in permissions:
        if not isinstance(permission, dict) or permission.get("action") != "write":
            continue
        resource = permission.get("resource")
        if (
            isinstance(resource, dict)
            and resource.get("type") == "buckets"
            and resource.get("id") == bucket_id
        ):
            return True
    return False


def _existing_bucket_write_token(authorizations: Any, bucket_id: str) -> str | None:
    """Return the recoverable token for the active PurpleAir authorization.

    Args:
        authorizations: Candidate authorization list from InfluxDB.
        bucket_id: Exact bucket identifier required by the PurpleAir collector.

    Returns:
        The existing token, or ``None`` when no active PurpleAir authorization exists.

    Raises:
        ValueError: If the response shape, matching permission, or token is invalid.
    """

    if not isinstance(authorizations, list):
        raise ValueError("InfluxDB authorizations response has no authorization list")
    for authorization in authorizations:
        if not isinstance(authorization, dict):
            continue
        if authorization.get("description") != AUTHORIZATION_DESCRIPTION:
            continue
        if authorization.get("status") == "inactive":
            continue
        if not _has_bucket_write_permission(authorization, bucket_id):
            raise ValueError(
                "Existing IHV PurpleAir collector authorization has the wrong permissions"
            )
        token = authorization.get("token")
        if not isinstance(token, str) or not token or token == "redacted":
            raise ValueError("Existing IHV PurpleAir collector token cannot be recovered")
        return token
    return None


def _create_bucket_write_token(
    request_context: InfluxRequestContext,
    *,
    org_id: str,
    bucket_id: str,
) -> str:
    """Create and validate the least-privilege PurpleAir authorization token.

    Args:
        request_context: Authenticated InfluxDB request settings.
        org_id: InfluxDB organization that owns the target bucket.
        bucket_id: Exact bucket identifier required by the PurpleAir collector.

    Returns:
        The newly created bucket-write token.

    Raises:
        ValueError: If creation fails or InfluxDB returns an invalid authorization.
    """

    try:
        created = api_json_request(
            request_context,
            "/api/v2/authorizations",
            method="POST",
            payload={
                "description": AUTHORIZATION_DESCRIPTION,
                "orgID": org_id,
                "permissions": [
                    {
                        "action": "write",
                        "resource": {"id": bucket_id, "type": "buckets"},
                    }
                ],
            },
        )
    except HTTPError as error:
        with error:
            detail = error.read().decode("utf-8", errors="replace")[:500]
        raise ValueError(
            f"InfluxDB authorization creation failed with HTTP {error.code}: {detail}"
        ) from error
    token = created.get("token")
    if not isinstance(token, str) or not token:
        raise ValueError("Created InfluxDB authorization did not return its token")
    if not _has_bucket_write_permission(created, bucket_id):
        raise ValueError("Created InfluxDB authorization has the wrong permissions")
    return token


def ensure_bucket_write_token(
    request_context: InfluxRequestContext,
    *,
    org_id: str,
    bucket_id: str,
) -> tuple[str, bool]:
    """Return an existing or newly created bucket-scoped PurpleAir write token.

    Args:
        request_context: Authenticated InfluxDB request settings.
        org_id: InfluxDB organization used to discover and create authorizations.
        bucket_id: Exact bucket identifier required by the PurpleAir collector.

    Returns:
        A token and whether this call created its authorization.

    Raises:
        ValueError: If discovery or creation returns an invalid authorization contract.
    """

    query = urlencode({"orgID": org_id})
    payload = api_get_json(request_context, f"/api/v2/authorizations?{query}")
    token = _existing_bucket_write_token(payload.get("authorizations", []), bucket_id)
    if token is not None:
        return token, False
    return _create_bucket_write_token(
        request_context,
        org_id=org_id,
        bucket_id=bucket_id,
    ), True


__all__ = ["AUTHORIZATION_DESCRIPTION", "ensure_bucket_write_token"]
