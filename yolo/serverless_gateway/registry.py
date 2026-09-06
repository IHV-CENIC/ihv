"""Upstream discovery for the direct CVAT serverless gateway."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Mapping, Sequence
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request as UrlRequest
from urllib.request import urlopen


LOGGER = logging.getLogger("cvat_serverless_gateway")


class Upstream(Protocol):
    """Minimal contract used by the gateway and its deterministic tests."""

    def functions(self) -> Mapping[str, dict[str, Any]]:
        """Return the Nuclio-shaped function documents from one service."""

    def invoke(self, function: str, payload: Mapping[str, Any]) -> Any:
        """Invoke one function through its native direct-shim endpoint."""


class HttpUpstream:
    """Small standard-library client for a direct CVAT serverless shim."""

    def __init__(self, base_url: str) -> None:
        """Bind the registry to one upstream, with a bounded request timeout.

        Args:
            base_url: Upstream function-registry base URL.
        """

        self.base_url = base_url.strip().rstrip("/")
        self.timeout = float(os.environ.get("CVAT_UPSTREAM_TIMEOUT_SECONDS", "2"))

    def functions(self) -> Mapping[str, dict[str, Any]]:
        """List the functions the upstream serves.

        Raises:
            ValueError: If the upstream returns something other than a function map.
        """

        payload = self._request("/api/functions")
        if not isinstance(payload, dict):
            raise ValueError(f"invalid function document from {self.base_url}")
        return payload

    def invoke(self, function: str, payload: Mapping[str, Any]) -> Any:
        """Invoke one named upstream function with its payload."""

        return self._request(
            "/api/function_invocations",
            payload,
            {"x-nuclio-function-name": function, "x-nuclio-path": "/"},
        )

    def _request(
        self,
        path: str,
        payload: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Any:
        """Send one bounded upstream request, choosing the method from the payload.

        A request carrying a body is a POST and one without is a GET, which matches the
        upstream registry contract.

        Args:
            path: Upstream path, appended to the base URL.
            payload: JSON body, or None for a read.
            headers: Extra headers the upstream requires.

        Returns:
            The decoded response.
        """

        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = UrlRequest(self.base_url + path, data=body, method="POST" if body else "GET")
        request.add_header("accept", "application/json")
        if body is not None:
            request.add_header("content-type", "application/json")
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            with urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
            raise RuntimeError(f"serverless upstream unavailable: {self.base_url}") from error


def upstreams_from_env() -> tuple[HttpUpstream, ...]:
    """Read the comma-separated internal upstream URLs from the Deployment env."""
    raw_urls = os.environ.get("CVAT_SERVERLESS_UPSTREAMS", "")
    return tuple(HttpUpstream(url) for url in raw_urls.split(",") if url.strip())


def discover(upstreams: Sequence[Upstream]) -> dict[str, tuple[Upstream, dict[str, Any]]]:
    """Discover ready functions and reject a duplicate function name deterministically."""
    discovered: dict[str, tuple[Upstream, dict[str, Any]]] = {}
    for upstream in upstreams:
        try:
            documents = upstream.functions()
        except RuntimeError as error:
            LOGGER.info("skipping unavailable CVAT serverless upstream: %s", error)
            continue
        for name, document in documents.items():
            if name in discovered:
                raise ValueError(f"duplicate CVAT serverless function name: {name}")
            discovered[name] = (upstream, document)
    return discovered
