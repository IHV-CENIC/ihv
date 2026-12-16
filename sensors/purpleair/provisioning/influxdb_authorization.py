"""Provision the least-privilege InfluxDB write token for PurpleAir collection."""

from __future__ import annotations

from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode

from sensors.influxdb.management.bucket_authorization import BucketAuthorization
from sensors.influxdb.management.influxdb_api import api_get_json, api_json_request
from sensors.influxdb.management.influxdb_auth import InfluxRequestContext


# The collector accepts a recoverable token whose permissions include the bucket write.
COLLECTOR_AUTHORIZATION = BucketAuthorization(
    description="IHV PurpleAir collector",
    action="write",
    exact=False,
)


def _existing_bucket_write_token(authorizations: Any, bucket_id: str) -> str | None:
    """Return the recoverable token for the first active PurpleAir authorization.

    Args:
        authorizations: Candidate authorization list from InfluxDB.
        bucket_id: Exact bucket identifier required by the PurpleAir collector.

    Returns:
        The existing token, or ``None`` when no active PurpleAir authorization exists.

    Raises:
        ValueError: If the response shape, matching permission, or token is invalid.
    """

    authorization = next(
        COLLECTOR_AUTHORIZATION.active_matches(authorizations, bucket_id=bucket_id), None
    )
    if authorization is None:
        return None
    token = authorization.get("token")
    if not isinstance(token, str) or not token or token == "redacted":
        raise ValueError("Existing IHV PurpleAir collector token cannot be recovered")
    return token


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
            payload=COLLECTOR_AUTHORIZATION.request_payload(
                org_id=org_id, bucket_id=bucket_id
            ),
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
    COLLECTOR_AUTHORIZATION.require_created_scope(created, bucket_id=bucket_id)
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


__all__ = ["COLLECTOR_AUTHORIZATION", "ensure_bucket_write_token"]
