"""Build synthetic monitor check payloads for isolated delivery validation."""

from k8s.failure_logging.k8s_failure_alert_state import STATUS_FAILING, STATUS_OK
from k8s.failure_logging.k8s_failure_alert_monitor import send_delivery_validation_pair
from k8s.failure_logging.send_k8s_failure_alert import AlertTransition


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

    name = "alert-delivery-validation"
    return send_delivery_validation_pair(
        AlertTransition(
            resource_type=resource_type,
            resource_name=name,
            namespace=namespace,
            status=STATUS_FAILING,
            reason=failure_reason,
            exit_code="1",
        ),
        AlertTransition(
            resource_type=resource_type,
            resource_name=name,
            namespace=namespace,
            status=STATUS_OK,
            reason=recovery_reason,
            exit_code="0",
        ),
        failure_details={
            "name": name,
            "ok": False,
            "summary": failure_reason,
            "details": {"synthetic": True},
        },
        recovery_details={
            "name": name,
            "ok": True,
            "summary": recovery_reason,
            "details": {"synthetic": True},
        },
    )
