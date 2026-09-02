"""Shared in-memory state harnesses for Kubernetes failure-alert tests."""

from __future__ import annotations

from dataclasses import dataclass, field
import json

from scripts import k8s_failure_alert_state


class InMemoryAlertStateStore:
    """Retain an isolated versioned alert-state document between helper calls."""

    def __init__(self) -> None:
        """Initialize the store with the canonical empty state document."""

        self.state = k8s_failure_alert_state.empty_state()

    def load(self) -> dict[str, object]:
        """Return a JSON-isolated copy of the latest stored document."""

        return json.loads(json.dumps(self.state))

    def write(self, state: dict[str, object]) -> None:
        """Retain a JSON-isolated state copy for the next helper invocation.

        Args:
            state: Versioned alert-state document to retain.
        """

        self.state = json.loads(json.dumps(state))


@dataclass
class RecordingAlertStateStoreFactory:
    """Return one in-memory store while recording requested workload identities.

    Attributes:
        store: Shared state store returned for every factory call.
        requests: Ordered keyword identities supplied to the environment factory.
    """

    store: InMemoryAlertStateStore = field(default_factory=InMemoryAlertStateStore)
    requests: list[dict[str, str]] = field(default_factory=list, init=False)

    def __call__(self, **identity: str) -> InMemoryAlertStateStore:
        """Record one workload identity and return the shared store.

        Args:
            **identity: Namespace and Kubernetes resource identity selected by the helper.

        Returns:
            Shared in-memory state store.
        """

        self.requests.append(identity)
        return self.store


__all__ = ["InMemoryAlertStateStore", "RecordingAlertStateStoreFactory"]
