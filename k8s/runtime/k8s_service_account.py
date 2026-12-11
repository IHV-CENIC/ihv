"""Build authenticated Kubernetes service-account API clients and TLS contexts.

Python 3.13 enabled strict RFC 5280 certificate checks in
``ssl.create_default_context``. The Nautilus cluster CA predates those checks and lacks an
Authority Key Identifier, so in-cluster clients must disable only the strict-X.509 flag while
continuing to validate the API server certificate, hostname, and mounted CA trust chain. The
shared client also centralizes JSON/text request encoding for failure capture and alert-state
persistence.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import wraps
import json
import os
from pathlib import Path
import ssl
from typing import Any
import urllib.error
import urllib.parse
import urllib.request


SERVICE_ACCOUNT_DIRECTORY = Path("/var/run/secrets/kubernetes.io/serviceaccount")
SERVICE_ACCOUNT_CA_PATH = SERVICE_ACCOUNT_DIRECTORY / "ca.crt"
_URLLIB3_PATCH_MARKER = "__ihv_service_account_ca_compat__"


class KubernetesApiError(RuntimeError):
    """Describe one HTTP rejection from the Kubernetes API.

    Attributes:
        method: HTTP method sent to the API server.
        path: Absolute Kubernetes API path without encoded query parameters.
        status_code: HTTP response status.
        detail: Decoded error response body.
    """

    def __init__(self, method: str, path: str, status_code: int, detail: str) -> None:
        """Initialize a transport error with stable caller-visible diagnostics.

        Args:
            method: HTTP method rejected by the API server.
            path: Absolute Kubernetes API path without query parameters.
            status_code: HTTP rejection status.
            detail: Decoded error response body.
        """

        self.method = method
        self.path = path
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"HTTP {status_code} for {path}: {detail}")


@dataclass(frozen=True)
class KubernetesServiceAccountClient:
    """Perform authenticated Kubernetes API requests from an in-cluster workload.

    Attributes:
        base_url: Kubernetes API origin including its HTTPS port.
        token: Initial bearer token, or the fixed token for an explicitly built client.
        context: TLS context anchored to the projected cluster CA.
        token_path: File to read again before each request so the client uses rotated tokens.
    """

    base_url: str
    token: str
    context: ssl.SSLContext
    token_path: Path | None = None

    @classmethod
    def from_environment(cls) -> "KubernetesServiceAccountClient":
        """Build a client from the projected service-account identity.

        ``KUBERNETES_SERVICEACCOUNT_DIR`` overrides the projected directory, as it does for the
        Bash kubeconfig writers.

        Returns:
            Client configured for the discovered Kubernetes service endpoint.

        Raises:
            OSError: If the projected token or CA file cannot be read.
        """

        directory = Path(
            os.environ.get("KUBERNETES_SERVICEACCOUNT_DIR", SERVICE_ACCOUNT_DIRECTORY)
        )
        token_path = directory / "token"
        token = token_path.read_text(encoding="utf-8").strip()
        context = build_service_account_ssl_context(directory / "ca.crt")
        host = os.environ.get("KUBERNETES_SERVICE_HOST", "kubernetes.default.svc")
        port = os.environ.get("KUBERNETES_SERVICE_PORT_HTTPS", "443")
        return cls(
            base_url=f"https://{host}:{port}",
            token=token,
            context=context,
            token_path=token_path,
        )

    def request(
        self,
        path: str,
        *,
        method: str = "GET",
        query: Mapping[str, str] | None = None,
        payload: Mapping[str, Any] | None = None,
        response_json: bool = True,
        accept_header: str | None = None,
        content_type: str | None = None,
        timeout: int = 20,
    ) -> Any:
        """Perform one authenticated Kubernetes API request.

        Args:
            path: Absolute Kubernetes API path beginning with ``/``.
            method: HTTP method sent to the API server.
            query: Optional query parameters encoded onto the request URL.
            payload: Optional JSON request body.
            response_json: Whether to decode the response as JSON instead of text.
            accept_header: Optional explicit ``Accept`` value. JSON is requested by default.
            content_type: Optional media type for a JSON request body.
            timeout: Socket timeout in seconds.

        Returns:
            Decoded JSON data when ``response_json`` is true, otherwise decoded response text.

        Raises:
            KubernetesApiError: If the Kubernetes API returns an HTTP error.
            OSError: If the projected token cannot be read.
            urllib.error.URLError: If the Kubernetes API cannot be reached.
            json.JSONDecodeError: If a requested JSON response is malformed.
        """

        query_string = "?" + urllib.parse.urlencode(query) if query else ""
        token = (
            self.token_path.read_text(encoding="utf-8").strip()
            if self.token_path is not None
            else self.token
        )
        headers: dict[str, str] = {"Authorization": f"Bearer {token}"}
        if accept_header is not None:
            headers["Accept"] = accept_header
        elif response_json:
            headers["Accept"] = "application/json"
        if content_type is not None:
            headers["Content-Type"] = content_type
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            url=f"{self.base_url}{path}{query_string}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(
                request, context=self.context, timeout=timeout
            ) as response:
                response_body = response.read()
        except urllib.error.HTTPError as exc:
            with exc:
                detail = exc.read().decode("utf-8", errors="replace")
            raise KubernetesApiError(method, path, exc.code, detail) from exc
        if response_json:
            return json.loads(response_body.decode("utf-8")) if response_body else {}
        return response_body.decode("utf-8", errors="replace")


def build_service_account_ssl_context(
    ca_path: str | Path = SERVICE_ACCOUNT_CA_PATH,
) -> ssl.SSLContext:
    """Return a CA-validating context compatible with the cluster certificate.

    Args:
        ca_path: Projected Kubernetes service-account CA certificate.

    Returns:
        Client TLS context that retains CA and hostname verification while allowing the
        cluster's pre-RFC-5280 CA certificate.
    """

    context = ssl.create_default_context(cafile=str(ca_path))
    context.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return context


def install_urllib3_service_account_ssl_context(
    ca_path: str | Path = SERVICE_ACCOUNT_CA_PATH,
) -> bool:
    """Use the compatible context only for urllib3 clients trusting the cluster CA.

    Kubernetes' Python client delegates TLS context creation to urllib3, which enables strict
    X.509 validation independently on Python 3.13 and newer. Patching ``PoolManager`` at its
    public constructor boundary keeps the exception scoped to clients configured with the
    projected service-account CA; unrelated HTTPS clients retain urllib3's defaults.

    Args:
        ca_path: Projected Kubernetes service-account CA certificate.

    Returns:
        ``True`` when the adapter was installed, or ``False`` when already installed.
    """
    import urllib3

    original_init = urllib3.PoolManager.__init__
    if getattr(original_init, _URLLIB3_PATCH_MARKER, False):
        return False

    expected_ca = str(ca_path)

    @wraps(original_init)
    def compatible_init(
        pool_manager: urllib3.PoolManager,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Attach the service-account SSL context to the projected-token pool manager.

        The context is substituted only for the exact certificate authority path the
        service account mounts, so an unrelated pool manager keeps its own settings. A
        caller that already supplied a context keeps it.
        """

        if str(kwargs.get("ca_certs", "")) == expected_ca and "ssl_context" not in kwargs:
            kwargs["ssl_context"] = build_service_account_ssl_context(ca_path)
        original_init(pool_manager, *args, **kwargs)

    setattr(compatible_init, _URLLIB3_PATCH_MARKER, True)
    setattr(urllib3.PoolManager, "__init__", compatible_init)
    return True


__all__ = [
    "KubernetesApiError",
    "KubernetesServiceAccountClient",
    "SERVICE_ACCOUNT_CA_PATH",
    "SERVICE_ACCOUNT_DIRECTORY",
    "build_service_account_ssl_context",
    "install_urllib3_service_account_ssl_context",
]
