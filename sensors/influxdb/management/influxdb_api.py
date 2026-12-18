"""Issue authenticated JSON and empty-response InfluxDB API requests."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from sensors.influxdb.management.influxdb_auth import InfluxRequestContext
from sensors.transport.http_transport import open_http_response, request_json
from common.io.json_helpers import required_json_container as _required_json_container


def api_json_request(
    request_context: InfluxRequestContext,
    path: str,
    *,
    method: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Issue an authenticated InfluxDB request and decode its JSON object response.

    Args:
        request_context: Authenticated request setup for the current operator run.
        path: API path, optionally including encoded query parameters.
        method: HTTP method used for the request.
        payload: Optional JSON object encoded as the request body.

    Returns:
        Decoded JSON object returned by the InfluxDB API.

    Raises:
        ValueError: If the response is empty or not a JSON object.
    """

    decoded = request_json(
        f"{request_context.base_url}{path}",
        method=method,
        headers=request_context.headers,
        payload=payload,
        ssl_context=request_context.ssl_context,
    )
    return _required_json_container(
        decoded,
        "response",
        dict,
        error_message="InfluxDB JSON response is not an object",
    )


def api_get_json(request_context: InfluxRequestContext, path: str) -> dict[str, Any]:
    """Issue an authenticated JSON GET request.

    Args:
        request_context: Authenticated request setup for the current operator run.
        path: API path, optionally including encoded query parameters.

    Returns:
        Decoded JSON object returned by the InfluxDB API.
    """

    return api_json_request(request_context, path, method="GET")


def api_empty_request(
    request_context: InfluxRequestContext,
    path: str,
    *,
    method: str,
) -> int:
    """Issue an authenticated request whose successful response has no JSON body.

    Args:
        request_context: Authenticated request setup for the current operator run.
        path: API path, optionally including encoded query parameters.
        method: HTTP method used for the request.

    Returns:
        HTTP status code from the successful response.
    """

    with open_http_response(
        f"{request_context.base_url}{path}",
        method=method,
        headers=request_context.headers,
        ssl_context=request_context.ssl_context,
    ) as response:
        return response.status


def resolve_bucket_id(
    request_context: InfluxRequestContext,
    *,
    org_id: str,
    bucket_name: str,
) -> str:
    """Resolve one exact live InfluxDB bucket ID inside the selected organization.

    The lookup filters by organization and name on the server, so it reads one bucket
    page whatever the number of buckets.

    Args:
        request_context: Authenticated InfluxDB request settings.
        org_id: Organization identifier containing the bucket.
        bucket_name: Exact bucket name to resolve.

    Returns:
        Unique live bucket identifier.

    Raises:
        ValueError: If the response is malformed or has no unique usable match.
    """

    query = urlencode({"orgID": org_id, "name": bucket_name})
    payload = api_get_json(request_context, f"/api/v2/buckets?{query}")
    buckets = payload.get("buckets")
    if not isinstance(buckets, list):
        raise ValueError("InfluxDB bucket lookup returned no bucket list")
    exact = [
        bucket
        for bucket in buckets
        if isinstance(bucket, dict) and bucket.get("name") == bucket_name
    ]
    if len(exact) != 1:
        raise ValueError(
            f"InfluxDB bucket lookup expected one {bucket_name!r} result, found {len(exact)}"
        )
    identifier = exact[0].get("id")
    if not isinstance(identifier, str) or not identifier:
        raise ValueError(f"InfluxDB bucket {bucket_name!r} has no ID")
    return identifier


__all__ = ["api_empty_request", "api_get_json", "api_json_request", "resolve_bucket_id"]
