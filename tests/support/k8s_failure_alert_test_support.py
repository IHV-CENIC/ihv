"""Shared state harnesses and SMTP environment for Kubernetes failure-alert tests."""

from __future__ import annotations

from dataclasses import dataclass, field
import json

import pytest

from k8s.failure_logging import k8s_failure_alert_state
from k8s.failure_logging import send_k8s_failure_alert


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


def set_required_smtp_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Populate the minimum audited SMTP environment required by the alert helper.

    Sets the SMTP host, port, security, sender, and recipient the helper validates
    before delivery, plus the audit URL and token. Records of accepted deliveries
    are discarded so tests never reach the audit endpoint. Clears the recovery,
    notification-enabled, and subject-prefix overrides so each test declares its own.

    Args:
        monkeypatch: Fixture that restores the process environment after the test.
    """

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_SECURITY", "none")
    monkeypatch.setenv("SMTP_FROM", "alerts@example.test")
    monkeypatch.setenv("ALERT_EMAIL_TO", "ops@example.test")
    monkeypatch.setenv("FAILURE_ALERT_AUDIT_URL", "https://audit.example.test/events")
    monkeypatch.setenv("FAILURE_ALERT_AUDIT_TOKEN", "audit-token")
    monkeypatch.setattr(
        send_k8s_failure_alert._audit,
        "record_delivery",
        lambda _settings, _record: None,
    )
    monkeypatch.delenv("SEND_RECOVERY_ALERTS", raising=False)
    monkeypatch.delenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", raising=False)
    monkeypatch.delenv("ALERT_EMAIL_SUBJECT_PREFIX", raising=False)


__all__ = [
    "InMemoryAlertStateStore",
    "RecordingAlertStateStoreFactory",
    "set_required_smtp_env",
]
