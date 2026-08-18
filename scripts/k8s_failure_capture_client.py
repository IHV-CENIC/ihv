"""Perform read-only Kubernetes API requests for Python failure-log capture."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import ssl
from typing import Any
import urllib.error
import urllib.parse
import urllib.request


@dataclass(frozen=True)
class KubernetesClient:
    """Perform read-only Kubernetes API requests with an in-cluster service account.

    Attributes:
        base_url: Kubernetes API origin including its HTTPS port.
        token: Bearer token read from the projected service-account mount.
        context: TLS context anchored to the projected cluster CA.
    """

    base_url: str
    token: str
    context: ssl.SSLContext

    @classmethod
    def from_environment(cls) -> "KubernetesClient":
        """Build a client from the current pod's service-account mount.

        Returns:
            Client configured for the discovered Kubernetes service endpoint.

        Raises:
            OSError: If the projected token or CA file cannot be read.
        """

        token = (
            Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
            .read_text(encoding="utf-8")
            .strip()
        )
        context = ssl.create_default_context(
            cafile="/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
        )
        host = os.environ.get("KUBERNETES_SERVICE_HOST", "kubernetes.default.svc")
        port = os.environ.get("KUBERNETES_SERVICE_PORT_HTTPS", "443")
        return cls(base_url=f"https://{host}:{port}", token=token, context=context)

    def request(
        self,
        path: str,
        *,
        query: dict[str, str] | None = None,
        response_json: bool = True,
        accept_header: str | None = None,
    ) -> Any:
        """Perform one authenticated GET request against the Kubernetes API.

        Args:
            path: Absolute Kubernetes API path beginning with ``/``.
            query: Optional query parameters encoded onto the request URL.
            response_json: Whether to decode the response as JSON instead of text.
            accept_header: Optional explicit ``Accept`` value. JSON is requested by default.

        Returns:
            Decoded JSON data when ``response_json`` is true, otherwise decoded response text.

        Raises:
            RuntimeError: If the Kubernetes API returns an HTTP error.
            urllib.error.URLError: If the Kubernetes API cannot be reached.
            json.JSONDecodeError: If a requested JSON response is malformed.
        """

        query_string = ""
        if query:
            query_string = "?" + urllib.parse.urlencode(query)
        headers: dict[str, str] = {"Authorization": f"Bearer {self.token}"}
        if accept_header is not None:
            headers["Accept"] = accept_header
        elif response_json:
            headers["Accept"] = "application/json"
        request = urllib.request.Request(
            url=f"{self.base_url}{path}{query_string}",
            headers=headers,
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, context=self.context, timeout=20) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            with exc:
                message = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {exc.code} for {path}: {message}") from exc
        if response_json:
            return json.loads(body.decode("utf-8")) if body else {}
        return body.decode("utf-8", errors="replace")


__all__ = ["KubernetesClient"]
