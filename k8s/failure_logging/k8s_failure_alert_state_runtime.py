"""Select the failure-alert state store: a local JSON file or a CronJob annotation."""

from __future__ import annotations

from typing import Any, Protocol

from k8s.failure_logging.k8s_failure_alert_state import (
    FileAlertStateStore,
    state_file_path,
)
from k8s.failure_logging.k8s_failure_alert_state_kubernetes import (
    KUBERNETES_ANNOTATION_BACKEND,
    KubernetesAnnotationStateStore,
)


class AlertStateStore(Protocol):
    """Persist one transition-state document through its selected backend."""

    def load(self) -> dict[str, Any]:
        """Return the stored state document."""

    def write(self, state: dict[str, Any]) -> None:
        """Replace the stored state document."""


def load_transition_state(
    *,
    backend: str,
    namespace: str,
    resource_type: str,
    resource_name: str,
    explicit_file_path: str,
    state_owner_namespace: str = "",
    state_owner_resource_type: str = "",
    state_owner_resource_name: str = "",
) -> tuple[dict[str, Any], AlertStateStore]:
    """Load transition state through the selected persistence backend.

    Args:
        backend: Configured backend name; blank and ``"file"`` select local JSON.
        namespace: Kubernetes namespace containing the stable workload.
        resource_type: Stable workload kind used for annotation persistence.
        resource_name: Stable workload name used for annotation persistence.
        explicit_file_path: Optional caller-selected JSON state path.
        state_owner_namespace: Optional namespace containing the annotation owner.
        state_owner_resource_type: Optional Kubernetes kind owning the annotation.
        state_owner_resource_name: Optional stable Kubernetes object owning the annotation.

    Returns:
        Mutable state and the store that must persist it with ``write``.

    Raises:
        ValueError: If the backend is unsupported or Kubernetes identity is invalid.
        OSError: If state files or projected Kubernetes credentials cannot be read.
        RuntimeError: If Kubernetes rejects the state read.
    """

    selected_backend = backend.strip()
    store: AlertStateStore
    if selected_backend == KUBERNETES_ANNOTATION_BACKEND:
        store = KubernetesAnnotationStateStore.from_environment(
            namespace=state_owner_namespace or namespace,
            resource_type=state_owner_resource_type or resource_type,
            resource_name=state_owner_resource_name or resource_name,
        )
    elif selected_backend in {"", "file"}:
        store = FileAlertStateStore(state_file_path(explicit_file_path))
    else:
        raise ValueError(f"Unsupported FAILURE_ALERT_STATE_BACKEND: {selected_backend}")
    return store.load(), store


__all__ = ["AlertStateStore", "load_transition_state"]
