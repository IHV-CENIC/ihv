"""Build TLS contexts for Kubernetes service-account API clients.

Python 3.13 enabled strict RFC 5280 certificate checks in
``ssl.create_default_context``. The Nautilus cluster CA predates those checks and lacks an
Authority Key Identifier, so in-cluster clients must disable only the strict-X.509 flag while
continuing to validate the API server certificate, hostname, and mounted CA trust chain.
"""

from __future__ import annotations

from functools import wraps
from pathlib import Path
import ssl
from typing import Any


SERVICE_ACCOUNT_CA_PATH = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")
_URLLIB3_PATCH_MARKER = "__ihv_service_account_ca_compat__"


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
        if str(kwargs.get("ca_certs", "")) == expected_ca and "ssl_context" not in kwargs:
            kwargs["ssl_context"] = build_service_account_ssl_context(ca_path)
        original_init(pool_manager, *args, **kwargs)

    setattr(compatible_init, _URLLIB3_PATCH_MARKER, True)
    setattr(urllib3.PoolManager, "__init__", compatible_init)
    return True


__all__ = [
    "SERVICE_ACCOUNT_CA_PATH",
    "build_service_account_ssl_context",
    "install_urllib3_service_account_ssl_context",
]
