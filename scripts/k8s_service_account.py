"""Build TLS contexts for Kubernetes service-account API clients.

Python 3.13 enabled strict RFC 5280 certificate checks in
``ssl.create_default_context``. The Nautilus cluster CA predates those checks and lacks an
Authority Key Identifier, so in-cluster clients must disable only the strict-X.509 flag while
continuing to validate the API server certificate, hostname, and mounted CA trust chain.
"""

from __future__ import annotations

from pathlib import Path
import ssl


SERVICE_ACCOUNT_CA_PATH = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")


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


__all__ = ["SERVICE_ACCOUNT_CA_PATH", "build_service_account_ssl_context"]
