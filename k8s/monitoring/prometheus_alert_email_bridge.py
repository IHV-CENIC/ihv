#!/usr/bin/env python3
"""Relay critical IHV Prometheus alerts through the shared SMTP alert harness.

Only critical series get immediate failing and recovery messages. Warning series go to the
four-hourly digest in :mod:`k8s.monitoring.prometheus_alert_digest`. Failure capture still
covers every firing series. :mod:`k8s.monitoring.prometheus_alert_contract` owns that policy.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
import sys
import tempfile
from typing import Any

from k8s.failure_logging.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    previous_status,
)
from k8s.failure_logging.k8s_failure_alert_state_kubernetes import (
    KubernetesAnnotationStateStore,
)
from common.config.environment import text_env
from k8s.monitoring import prometheus_alert_contract
from k8s.monitoring import prometheus_alert_poll_state
from k8s.monitoring import prometheus_alert_query
from k8s.monitoring import prometheus_terminal_job_alerts
from k8s.monitoring.prometheus_alert_scope import DEFAULT_ALERT_TEAM, AlertScope
from k8s.monitoring.prometheus_failure_capture import (
    capture_job_failure_alerts,
    controller_event_cursor,
)
from k8s.monitoring.prometheus_failure_targets import controller_failure_alerts
from k8s.failure_logging.k8s_failure_alert_monitor import (
    delivery_validation_requested as _delivery_validation_requested,
    send_delivery_validation_pair as _send_delivery_validation_pair,
    send_transition_with_json_details as _send_transition_with_json_details,
)
from k8s.failure_logging.send_k8s_failure_alert import (
    AlertTransition,
    send_transition,
)


BRIDGE_RESOURCE_TYPE = "prometheus-alert-bridge"
BRIDGE_RESOURCE_NAME = "prometheus-api"


def _state_store(scope: AlertScope) -> KubernetesAnnotationStateStore:
    """Return the CronJob-backed shared transition-state store."""

    return KubernetesAnnotationStateStore.from_environment(
        namespace=scope.namespace,
        resource_type="cronjob",
        resource_name=scope.bridge_cronjob,
    )


def _fetch_alerts(scope: AlertScope) -> list[dict[str, Any]]:
    """Fetch firing IHV alerts through the bounded scoped-query owner."""

    alerts = prometheus_alert_query.fetch_firing_alerts(scope=scope)
    return prometheus_terminal_job_alerts.confirm_failures(alerts)


def _send_transition(
    *,
    scope: AlertScope,
    namespace: str | None = None,
    resource_type: str,
    resource_name: str,
    status: str,
    reason: str,
    details_file: str = "",
    details: Mapping[str, object] | None = None,
) -> int:
    """Invoke the SMTP sender with the bridge's shared CronJob annotation owner.

    Args:
        scope: Alert scope that names the bridge namespace and state-owner CronJob.
        namespace: Optional alert-series namespace. The bridge namespace is used when omitted.
        resource_type: Logical alert kind used in transition identity.
        resource_name: Logical alert-series identity.
        status: Current transition status.
        reason: Operator-facing transition explanation.
        details_file: Optional caller-owned diagnostic file, used for plain-text outage
            details.
        details: Optional JSON diagnostic mapping whose temporary artifact is sender-owned.

    Returns:
        The shared transition sender's exit code.
    """

    transition = AlertTransition(
        resource_type=resource_type,
        resource_name=resource_name,
        namespace=namespace or scope.namespace,
        status=status,
        reason=reason,
        details_file=details_file,
        state_owner_namespace=scope.namespace,
        state_owner_resource_type="cronjob",
        state_owner_resource_name=scope.bridge_cronjob,
    )
    if details is not None:
        return _send_transition_with_json_details(transition, details)
    return send_transition(transition)


def _validate_delivery() -> int:
    """Send an explicit failure/recovery pair without changing production alert state."""

    namespace = AlertScope.from_environment().namespace
    return _send_delivery_validation_pair(
        AlertTransition(
            resource_type="prometheus-alert-validation",
            resource_name="intentional-delivery-test",
            namespace=namespace,
            reason="Intentional SMTP delivery validation; no production alert fired.",
        ),
        AlertTransition(
            resource_type="prometheus-alert-validation",
            resource_name="intentional-delivery-test",
            namespace=namespace,
            status=STATUS_OK,
            reason="Intentional SMTP delivery validation completed successfully.",
        ),
    )


def _record_query_outage(
    scope: AlertScope,
    store: KubernetesAnnotationStateStore,
    state: dict[str, Any],
    exc: Exception,
) -> int:
    """Persist repeated outages and report their transition through the shared sender."""

    failure_count, failure_threshold = prometheus_alert_poll_state.record_fetch_failure(state)
    store.write(state)
    if failure_count < failure_threshold:
        print(
            "Prometheus alert query unavailable; suppressing outage transition until "
            f"{failure_threshold} consecutive checks fail "
            f"(current={failure_count}): {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 0
    if (
        previous_status(
            state,
            namespace=scope.namespace,
            resource_type=BRIDGE_RESOURCE_TYPE,
            resource_name=BRIDGE_RESOURCE_NAME,
        )
        == STATUS_FAILING
    ):
        print(
            "Prometheus alert query remains unavailable after "
            f"{failure_count} consecutive checks: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 0
    with tempfile.TemporaryDirectory(prefix="ihv-prometheus-api-failure-") as temp_dir:
        details_path = Path(temp_dir) / "prometheus-api-error.txt"
        details_path.write_text(
            f"consecutive_failures={failure_count}\n"
            f"required_failures={failure_threshold}\n"
            f"{type(exc).__name__}: {exc}\n",
            encoding="utf-8",
        )
        transition_exit_code = _send_transition(
            scope=scope,
            resource_type=BRIDGE_RESOURCE_TYPE,
            resource_name=BRIDGE_RESOURCE_NAME,
            status=STATUS_FAILING,
            reason=(
                "The scoped Prometheus alert query failed for "
                f"{failure_count} consecutive scheduled checks."
            ),
            details_file=str(details_path),
        )
    print(
        f"Prometheus alert query unavailable after {failure_count} consecutive checks: {exc}",
        file=sys.stderr,
    )
    # The durable bridge state and transition email represent the upstream outage. Avoid
    # manufacturing a failed Job on every poll, while still propagating sender and state
    # errors.
    return transition_exit_code


def run_bridge() -> int:
    """Reconcile Prometheus firing state into transition-aware SMTP notifications."""

    scope = AlertScope.from_environment()
    store = _state_store(scope)
    state = store.load()
    outage: Exception | None = None
    try:
        alerts = _fetch_alerts(scope)
    except Exception as exc:
        outage = exc
        # The query settings reject a scope without namespaces. That configuration error is
        # an outage of the whole poll, with no partial observations to deliver.
        if not scope.namespaces:
            return _record_query_outage(scope, store, state, exc)
        alerts = prometheus_terminal_job_alerts.outage_failures(exc, scope=scope)

    if outage is None:
        if prometheus_alert_poll_state.clear_fetch_failures(state):
            store.write(state)

        if (
            previous_status(
                state,
                namespace=scope.namespace,
                resource_type=BRIDGE_RESOURCE_TYPE,
                resource_name=BRIDGE_RESOURCE_NAME,
            )
            == STATUS_FAILING
        ):
            _send_transition(
                scope=scope,
                resource_type=BRIDGE_RESOURCE_TYPE,
                resource_name=BRIDGE_RESOURCE_NAME,
                status=STATUS_OK,
                reason="The scoped Prometheus alert query is readable again.",
            )
            state = store.load()

    current = prometheus_alert_contract.firing_alerts(alerts, scope=scope)
    if prometheus_terminal_job_alerts.retain_pending_deliveries(current, state):
        store.write(state)
    outage_result = 0
    capture_enabled = text_env("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES") == "1"
    if outage is not None:
        outage_result = _record_query_outage(scope, store, state, outage)
        if not current and not capture_enabled:
            return outage_result
        state = store.load()

    capture_failed = False
    if capture_enabled:
        controller_events = None
        if "ihv-cenic" in scope.namespaces and scope.team == DEFAULT_ALERT_TEAM:
            try:
                controller_events = controller_failure_alerts(
                    cursor=controller_event_cursor(state)
                )
            except Exception as error:
                print(
                    "WARNING: Native Job controller events unavailable: "
                    f"{type(error).__name__}",
                    file=sys.stderr,
                )
        _, capture_failed = capture_job_failure_alerts(
            current, state, controller_events=controller_events, persist=store.write
        )
    if outage is not None and not current:
        return outage_result or int(capture_failed)
    immediate = prometheus_alert_contract.immediate_alerts(current)
    previous = prometheus_alert_contract.previous_firing_alerts(
        state,
        namespaces=scope.namespaces,
    )
    recoveries: set[tuple[str, str]] = set()
    if outage is None:
        # Every firing series counts as present, so a series whose rule became a warning
        # keeps its failing record and recovers only when it stops.
        recoveries, recovery_state_changed = prometheus_alert_poll_state.confirmed_recoveries(
            state,
            current=set(current),
            previous=previous,
        )
        if recoveries:
            try:
                recoveries = prometheus_alert_query.confirm_resolved_alerts(
                    recoveries, scope=scope
                )
            except Exception as exc:
                print(
                    "WARNING: Prometheus recovery confirmation unavailable; "
                    f"deferring recovery: {type(exc).__name__}: {exc}",
                    file=sys.stderr,
                )
                recoveries = set()
        if recovery_state_changed:
            store.write(state)
    new_alerts = [
        (identity, immediate[identity]) for identity in sorted(immediate.keys() - previous)
    ]
    for (namespace, resource_name), alert in new_alerts:
        _send_transition(
            scope=scope,
            namespace=namespace,
            resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
            resource_name=resource_name,
            status=STATUS_FAILING,
            reason=prometheus_alert_contract.alert_reason(alert),
            details=alert,
        )
    for namespace, resource_name in sorted(recoveries):
        _send_transition(
            scope=scope,
            namespace=namespace,
            resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
            resource_name=resource_name,
            status=STATUS_OK,
            reason="The Prometheus alert is no longer firing.",
        )

    state = store.load()
    if prometheus_terminal_job_alerts.retain_pending_deliveries({}, state):
        store.write(state)

    if outage is None:
        print(
            f"Prometheus email bridge reconciled {len(current)} firing IHV alert series "
            f"({len(immediate)} critical)."
        )
    else:
        print(
            f"Prometheus outage poll processed {len(current)} confirmed terminal Job alerts."
        )
    return outage_result or int(capture_failed)


def main(argv: list[str] | None = None) -> int:
    """Run the production bridge or its explicit delivery validation.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        The bridge or intentional delivery-validation exit status.
    """

    validate_delivery = _delivery_validation_requested(
        argv,
        description=__doc__,
        option="--validate-delivery",
        help_text="send a clearly labeled SMTP failure/recovery validation pair",
    )
    return _validate_delivery() if validate_delivery else run_bridge()


if __name__ == "__main__":
    raise SystemExit(main())
