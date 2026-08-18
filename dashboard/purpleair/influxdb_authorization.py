"""Provision the least-privilege InfluxDB write token for PurpleAir collection."""

from __future__ import annotations

from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode

from dashboard.influxdb.influxdb_common import (
    InfluxRequestContext,
    api_get_json,
    api_json_request,
)


AUTHORIZATION_DESCRIPTION = "IHV PurpleAir collector"


def _has_bucket_write_permission(authorization: dict[str, Any], bucket_id: str) -> bool:
    """Return whether an authorization can write to exactly the target bucket."""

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


def ensure_bucket_write_token(
    request_context: InfluxRequestContext,
    *,
    org_id: str,
    bucket_id: str,
) -> tuple[str, bool]:
    """Return an existing or newly created bucket-scoped PurpleAir write token."""

    query = urlencode({"orgID": org_id})
    payload = api_get_json(request_context, f"/api/v2/authorizations?{query}")
    authorizations = payload.get("authorizations", [])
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
        return token, False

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
    return token, True


__all__ = ["AUTHORIZATION_DESCRIPTION", "ensure_bucket_write_token"]
