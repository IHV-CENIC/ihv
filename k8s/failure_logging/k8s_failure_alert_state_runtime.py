"""Select and dispatch Kubernetes failure-alert state persistence backends."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Union

from k8s.failure_logging.k8s_failure_alert_state import (
    load_state,
    state_file_path,
    write_state,
)
from k8s.failure_logging.k8s_failure_alert_state_kubernetes import (
    KUBERNETES_ANNOTATION_BACKEND,
    KubernetesAnnotationStateStore,
)


StateOwner = Union[Path, KubernetesAnnotationStateStore]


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
) -> tuple[dict[str, Any], StateOwner]:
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
        Mutable state and the direct owner that must persist it.

    Raises:
        ValueError: If the backend is unsupported or Kubernetes identity is invalid.
        OSError: If state files or projected Kubernetes credentials cannot be read.
        RuntimeError: If Kubernetes rejects the state read.
    """

    selected_backend = backend.strip()
    if selected_backend == KUBERNETES_ANNOTATION_BACKEND:
        store = KubernetesAnnotationStateStore.from_environment(
            namespace=state_owner_namespace or namespace,
            resource_type=state_owner_resource_type or resource_type,
            resource_name=state_owner_resource_name or resource_name,
        )
        return store.load(), store
    if selected_backend not in {"", "file"}:
        raise ValueError(f"Unsupported FAILURE_ALERT_STATE_BACKEND: {selected_backend}")
    path = state_file_path(explicit_file_path)
    return load_state(path), path


def persist_transition_state(owner: StateOwner, state: dict[str, Any]) -> None:
    """Persist transition state through its selected direct owner.

    Args:
        owner: Local path or Kubernetes annotation store selected during loading.
        state: Updated alert state document.
    """

    if isinstance(owner, Path):
        write_state(owner, state)
    else:
        owner.write(state)


__all__ = ["StateOwner", "load_transition_state", "persist_transition_state"]
