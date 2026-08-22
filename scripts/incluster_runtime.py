"""Guards for production operations that must execute inside Kubernetes."""

from __future__ import annotations

from collections.abc import Mapping
import os


def require_incluster_runtime(
    operation: str,
    environ: Mapping[str, str] | None = None,
) -> None:
    """Reject a production operation outside a Kubernetes Pod.

    Importable planning and transformation functions remain available to local tests. Only
    command entrypoints that query or mutate live services call this guard.
    """

    values = os.environ if environ is None else environ
    if not values.get("KUBERNETES_SERVICE_HOST") or not values.get("KUBERNETES_SERVICE_PORT"):
        raise RuntimeError(
            f"{operation} is an in-cluster operation; submit its Kubernetes Job instead"
        )


__all__ = ["require_incluster_runtime"]
