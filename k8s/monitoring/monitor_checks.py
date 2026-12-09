"""Report each named check of a monitor as its own transition alert.

A check monitor observes several independent conditions. Each condition becomes its own alert
resource, so one failing check does not hide the transitions of the others. The external
cluster monitor and the Mac archive watchdog share this owner. It also sends the isolated
failure and recovery pair that proves a monitor's alert delivery.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from k8s.failure_logging.k8s_failure_alert_state import STATUS_FAILING, STATUS_OK
from k8s.failure_logging.k8s_failure_alert_monitor import (
    send_delivery_validation_pair,
    send_transition_with_json_details,
)
from k8s.failure_logging.send_k8s_failure_alert import AlertTransition


_DELIVERY_VALIDATION_CHECK = "alert-delivery-validation"


@dataclass(frozen=True)
class CheckResult:
    """Represent one independently alertable monitor observation.

    Attributes:
        name: Stable alert resource name for the check.
        ok: Whether the current observation satisfies its contract.
        summary: Credential-free operator summary, also used as the transition reason.
        details: Structured credential-free evidence for diagnostics.
    """

    name: str
    ok: bool
    summary: str
    details: Mapping[str, Any]


def _transition(
    check: CheckResult,
    *,
    resource_type: str,
    namespace: str,
    state_file: str = "",
) -> AlertTransition:
    """Map one check onto the alert transition that carries its current state.

    Args:
        check: Observation to report.
        resource_type: Alert resource type shared by every check of the monitor.
        namespace: Namespace in the check's transition identity.
        state_file: File-backed transition state, or empty for isolated validation state.

    Returns:
        A failing transition with exit code 1, or an ok transition with exit code 0.
    """

    return AlertTransition(
        resource_type=resource_type,
        resource_name=check.name,
        namespace=namespace,
        status=STATUS_OK if check.ok else STATUS_FAILING,
        reason=check.summary,
        exit_code="0" if check.ok else "1",
        state_file=state_file,
    )


def send_check(
    check: CheckResult,
    *,
    resource_type: str,
    namespace: str,
    state_file: Path,
) -> int:
    """Send one check's current state, with the check itself as the JSON details.

    Args:
        check: Observation to report.
        resource_type: Alert resource type shared by every check of the monitor.
        namespace: Namespace in the check's transition identity.
        state_file: File that holds the monitor's transition state.

    Returns:
        The shared transition sender's exit code.
    """

    return send_transition_with_json_details(
        _transition(
            check,
            resource_type=resource_type,
            namespace=namespace,
            state_file=str(state_file),
        ),
        asdict(check),
    )


def send_check_delivery_validation_pair(
    *, resource_type: str, namespace: str, failure_reason: str, recovery_reason: str
) -> int:
    """Send synthetic failing and recovered checks through isolated alert state.

    Args:
        resource_type: Monitor identity used for both transitions.
        namespace: Monitor namespace used for both transitions.
        failure_reason: Intentional failure summary and transition reason.
        recovery_reason: Intentional recovery summary and transition reason.

    Returns:
        The greater exit status returned by the two alert deliveries.
    """

    synthetic = {"synthetic": True}
    failure = CheckResult(_DELIVERY_VALIDATION_CHECK, False, failure_reason, synthetic)
    recovery = CheckResult(_DELIVERY_VALIDATION_CHECK, True, recovery_reason, synthetic)
    return send_delivery_validation_pair(
        _transition(failure, resource_type=resource_type, namespace=namespace),
        _transition(recovery, resource_type=resource_type, namespace=namespace),
        failure_details=asdict(failure),
        recovery_details=asdict(recovery),
    )


__all__ = [
    "CheckResult",
    "send_check",
    "send_check_delivery_validation_pair",
]
