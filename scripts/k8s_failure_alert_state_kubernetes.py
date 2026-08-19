"""Persist failure-alert transition state on one Kubernetes workload annotation.

CronJob pods are ephemeral, so their local files cannot deduplicate alerts across
scheduled invocations. This module provides an opt-in state backend that stores the
existing versioned alert-state document on a stable CronJob without introducing a
PVC dependency into the health monitor.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import ssl
import sys
from typing import Any
import urllib.error
import urllib.request

from scripts.k8s_failure_alert_state import empty_state
from scripts.k8s_service_account import build_service_account_ssl_context


ANNOTATION_KEY = "ihv-cenic.org/failure-alert-state"
KUBERNETES_ANNOTATION_BACKEND = "kubernetes-annotation"
SERVICE_ACCOUNT_DIRECTORY = Path("/var/run/secrets/kubernetes.io/serviceaccount")


@dataclass(frozen=True)
class KubernetesAnnotationStateStore:
    """Read and write one CronJob's failure-alert state annotation.

    Attributes:
        base_url: Kubernetes API server origin.
        token: Projected service-account bearer token.
        context: TLS context that trusts the cluster certificate authority.
        namespace: Namespace containing the state-owning CronJob.
        resource_name: Stable CronJob name.
    """

    base_url: str
    token: str
    context: ssl.SSLContext
    namespace: str
    resource_name: str

    @classmethod
    def from_environment(
        cls,
        *,
        namespace: str,
        resource_type: str,
        resource_name: str,
    ) -> "KubernetesAnnotationStateStore":
        """Build a store from the projected in-cluster service-account identity.

        Args:
            namespace: Namespace containing the state-owning resource.
            resource_type: Stable alert resource type; only ``cronjob`` is accepted.
            resource_name: CronJob whose annotation owns transition state.

        Returns:
            Configured annotation store.

        Raises:
            ValueError: If the resource type is unsupported or cluster identity is absent.
            OSError: If the projected token or CA certificate cannot be read.
        """

        if resource_type != "cronjob":
            raise ValueError("Kubernetes alert state supports only a stable cronjob resource")
        if not namespace or not resource_name:
            raise ValueError("Kubernetes alert state requires a namespace and cronjob name")
        host = os.environ.get("KUBERNETES_SERVICE_HOST", "").strip()
        port = os.environ.get("KUBERNETES_SERVICE_PORT_HTTPS", "443").strip()
        if not host:
            raise ValueError("KUBERNETES_SERVICE_HOST is required for Kubernetes alert state")
        service_account_dir = Path(
            os.environ.get("KUBERNETES_SERVICEACCOUNT_DIR", SERVICE_ACCOUNT_DIRECTORY)
        )
        token = (service_account_dir / "token").read_text(encoding="utf-8").strip()
        if not token:
            raise ValueError("Projected Kubernetes service-account token is empty")
        context = build_service_account_ssl_context(service_account_dir / "ca.crt")
        return cls(
            base_url=f"https://{host}:{port}",
            token=token,
            context=context,
            namespace=namespace,
            resource_name=resource_name,
        )

    @property
    def resource_path(self) -> str:
        """Return the namespaced CronJob API path used for state operations.

        Returns:
            Absolute Kubernetes batch-v1 CronJob path.
        """

        return f"/apis/batch/v1/namespaces/{self.namespace}/cronjobs/{self.resource_name}"

    def _request(
        self,
        method: str,
        *,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Perform one authenticated Kubernetes JSON request.

        Args:
            method: HTTP method, either ``GET`` or ``PATCH``.
            payload: Optional merge-patch document.

        Returns:
            Decoded response object.

        Raises:
            RuntimeError: If Kubernetes rejects the request.
            urllib.error.URLError: If the API server cannot be reached.
            json.JSONDecodeError: If the response body is malformed.
        """

        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.token}",
        }
        if payload is not None:
            headers["Content-Type"] = "application/merge-patch+json"
        request = urllib.request.Request(
            f"{self.base_url}{self.resource_path}",
            data=body,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(
                request,
                context=self.context,
                timeout=20,
            ) as response:
                response_body = response.read()
        except urllib.error.HTTPError as exc:
            with exc:
                detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Kubernetes alert-state {method} failed with HTTP {exc.code}: {detail}"
            ) from exc
        return json.loads(response_body.decode("utf-8")) if response_body else {}

    def load(self) -> dict[str, Any]:
        """Load versioned transition state from the CronJob annotation.

        Returns:
            Existing alert state, or an empty state when the annotation is absent or malformed.
        """

        payload = self._request("GET")
        annotations = payload.get("metadata", {}).get("annotations", {})
        raw_state = annotations.get(ANNOTATION_KEY, "")
        if not raw_state:
            return empty_state()
        try:
            state = json.loads(raw_state)
        except json.JSONDecodeError as exc:
            print(
                f"WARNING: Kubernetes alert state annotation was invalid JSON: {exc}",
                file=sys.stderr,
            )
            return empty_state()
        if not isinstance(state, dict) or not isinstance(state.get("resources"), dict):
            print(
                "WARNING: Kubernetes alert state annotation was malformed; resetting",
                file=sys.stderr,
            )
            return empty_state()
        state.setdefault("version", 1)
        return state

    def write(self, state: dict[str, Any]) -> None:
        """Persist versioned transition state as a compact CronJob annotation.

        Args:
            state: Complete failure-alert state document.
        """

        self._request(
            "PATCH",
            payload={
                "metadata": {
                    "annotations": {
                        ANNOTATION_KEY: json.dumps(
                            state,
                            separators=(",", ":"),
                            sort_keys=True,
                        )
                    }
                }
            },
        )


__all__ = [
    "ANNOTATION_KEY",
    "KUBERNETES_ANNOTATION_BACKEND",
    "KubernetesAnnotationStateStore",
]
