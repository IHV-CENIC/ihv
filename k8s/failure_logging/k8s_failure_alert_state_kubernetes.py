"""Persist failure-alert transition state on one Kubernetes workload annotation.

CronJob pods are ephemeral, so their local files cannot deduplicate alerts across
scheduled invocations. This module provides an opt-in state backend that stores the
existing versioned alert-state document on a stable CronJob without introducing a
PVC dependency into the health monitor.
"""

from __future__ import annotations

from dataclasses import dataclass
import base64
import json
import os
from pathlib import Path
import sys
import time
import zlib
from typing import Any
from urllib.error import URLError

from k8s.failure_logging.k8s_failure_alert_state import empty_state
from k8s.runtime.k8s_service_account import (
    KubernetesApiError,
    KubernetesServiceAccountClient,
    build_service_account_ssl_context,
)


ANNOTATION_KEY = "ihv-cenic.org/failure-alert-state"
COMPRESSED_STATE_PREFIX = "zlib-base64:"
STATE_COMPRESSION_THRESHOLD = 32768
MAX_STATE_BYTES = 4 * 1024 * 1024
KUBERNETES_ANNOTATION_BACKEND = "kubernetes-annotation"
SERVICE_ACCOUNT_DIRECTORY = Path("/var/run/secrets/kubernetes.io/serviceaccount")


@dataclass(frozen=True)
class KubernetesAnnotationStateStore:
    """Read and write one CronJob's failure-alert state annotation.

    Attributes:
        client: Shared service-account-authenticated Kubernetes API transport.
        namespace: Namespace containing the state-owning CronJob.
        resource_name: Stable CronJob name.
    """

    client: KubernetesServiceAccountClient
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
            client=KubernetesServiceAccountClient(
                base_url=f"https://{host}:{port}",
                token=token,
                context=context,
            ),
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
        """Retry a throttled or timed-out read or perform one authenticated state write.

        Args:
            method: HTTP method, either ``GET`` or ``PATCH``.
            payload: Optional merge-patch document.

        Returns:
            Decoded response object.

        Raises:
            RuntimeError: If Kubernetes rejects the request.
            TimeoutError, urllib.error.URLError: If the API cannot complete the request.
            json.JSONDecodeError: If the response body is malformed.
        """

        retries = 0
        timeout_retried = False
        while True:
            try:
                return self.client.request(
                    self.resource_path,
                    method=method,
                    payload=payload,
                    content_type="application/merge-patch+json"
                    if payload is not None
                    else None,
                )
            except KubernetesApiError as exc:
                if method != "GET" or exc.status_code != 429 or retries >= 2:
                    raise RuntimeError(
                        f"Kubernetes alert-state {method} failed with HTTP "
                        f"{exc.status_code}: {exc.detail}"
                    ) from exc
            except (TimeoutError, URLError) as exc:
                reason = exc.reason if isinstance(exc, URLError) else exc
                if (
                    method != "GET"
                    or retries >= 2
                    or timeout_retried
                    or not isinstance(reason, TimeoutError)
                ):
                    raise
                timeout_retried = True
            retries += 1
            time.sleep(retries)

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
            if raw_state.startswith(COMPRESSED_STATE_PREFIX):
                packed = base64.b64decode(
                    raw_state[len(COMPRESSED_STATE_PREFIX) :], validate=True
                )
                decoder = zlib.decompressobj()
                unpacked = decoder.decompress(packed, MAX_STATE_BYTES + 1)
                if len(unpacked) > MAX_STATE_BYTES or not decoder.eof or decoder.unused_data:
                    raise ValueError("Compressed alert state is invalid or exceeds its limit")
                raw_state = unpacked.decode("utf-8")
            state = json.loads(raw_state)
        except (ValueError, zlib.error) as exc:
            print(
                "WARNING: Kubernetes alert state annotation was invalid JSON or encoding: "
                f"{exc}",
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
            payload={"metadata": {"annotations": {ANNOTATION_KEY: encode_alert_state(state)}}},
        )


def encode_alert_state(state: dict[str, Any]) -> str:
    """Encode the versioned alert state as it will appear in the Kubernetes annotation."""
    raw_state = json.dumps(state, separators=(",", ":"), sort_keys=True)
    raw_bytes = raw_state.encode("utf-8")
    if len(raw_bytes) > MAX_STATE_BYTES:
        raise ValueError("Alert state exceeds the supported uncompressed size")
    if len(raw_bytes) > STATE_COMPRESSION_THRESHOLD:
        return COMPRESSED_STATE_PREFIX + base64.b64encode(zlib.compress(raw_bytes)).decode(
            "ascii"
        )
    return raw_state


__all__ = [
    "ANNOTATION_KEY",
    "KUBERNETES_ANNOTATION_BACKEND",
    "KubernetesAnnotationStateStore",
    "encode_alert_state",
]
