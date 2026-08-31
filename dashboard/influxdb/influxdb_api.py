"""Issue authenticated JSON and empty-response InfluxDB API requests."""

from __future__ import annotations

import json
from typing import Any
from urllib.request import Request, urlopen

from dashboard.influxdb.influxdb_auth import InfluxRequestContext
from scripts.json_helpers import required_json_container as _required_json_container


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
        ValueError: If the response is not a JSON object.
    """

    data = None
    headers = {**request_context.headers, "Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(
        f"{request_context.base_url}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    with urlopen(request, context=request_context.ssl_context) as response:
        decoded = json.loads(response.read().decode("utf-8"))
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

    request = Request(
        f"{request_context.base_url}{path}",
        headers=request_context.headers,
        method=method,
    )
    with urlopen(request, context=request_context.ssl_context) as response:
        return response.status


__all__ = ["api_empty_request", "api_get_json", "api_json_request"]
