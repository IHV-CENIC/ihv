#!/usr/bin/env python3
"""Relay firing IHV Prometheus alerts through the shared SMTP alert harness."""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
import sys
import tempfile
from typing import Any

from k8s.failure_logging.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    previous_status,
    resource_key,
)
from k8s.failure_logging.k8s_failure_alert_state_kubernetes import (
    KubernetesAnnotationStateStore,
)
from common.config.environment import comma_separated_env, positive_int_env, text_env
from k8s.monitoring import prometheus_alert_contract
from k8s.monitoring import prometheus_alert_query
from k8s.monitoring import prometheus_terminal_job_alerts
from k8s.monitoring.prometheus_failure_capture import (
    capture_job_failure_alerts,
    controller_event_cursor,
    controller_failure_alerts,
    failure_target,
)
from k8s.failure_logging.send_k8s_failure_alert import (
    AlertTransition,
    delivery_validation_requested as _delivery_validation_requested,
    send_delivery_validation_pair as _send_delivery_validation_pair,
    send_transition,
    send_transition_with_json_details as _send_transition_with_json_details,
)


DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_NAMESPACES = ("nrp-thingsboard",)
DEFAULT_TEAM = "ihv"
DEFAULT_STATE_OWNER_NAME = "ihv-prometheus-alert-email"
BRIDGE_RESOURCE_TYPE = "prometheus-alert-bridge"
BRIDGE_RESOURCE_NAME = "prometheus-api"
_FETCH_STATE_KEY = "prometheus_alert_fetch"
_RECOVERY_STATE_KEY = "prometheus_alert_recovery_candidates"
_TERMINAL_PENDING_KEY = "prometheus_terminal_job_pending"


def _namespace() -> str:
    """Return the namespace recorded on every bridged alert."""

    return text_env("PROMETHEUS_ALERT_NAMESPACE", DEFAULT_NAMESPACE)


def _namespaces() -> tuple[str, ...]:
    """Return the nonempty, de-duplicated alert namespaces in configured order."""

    namespaces = comma_separated_env(
        "PROMETHEUS_ALERT_NAMESPACES",
        DEFAULT_NAMESPACES,
        blank_as_missing=True,
        deduplicate=True,
    )
    if not namespaces:
        raise ValueError("PROMETHEUS_ALERT_NAMESPACES must contain at least one namespace")
    return namespaces


def _team() -> str:
    """Return the team recorded on every bridged alert."""

    return text_env("PROMETHEUS_ALERT_TEAM", DEFAULT_TEAM)


def _state_owner_name() -> str:
    """Return the CronJob that owns the shared alert-state annotation."""

    return text_env("PROMETHEUS_ALERT_STATE_OWNER", DEFAULT_STATE_OWNER_NAME)


def _state_store() -> KubernetesAnnotationStateStore:
    """Return the CronJob-backed shared transition-state store."""

    return KubernetesAnnotationStateStore.from_environment(
        namespace=_namespace(),
        resource_type="cronjob",
        resource_name=_state_owner_name(),
    )


def _fetch_alerts() -> list[dict[str, Any]]:
    """Fetch firing IHV alerts through the bounded scoped-query owner."""

    alerts = prometheus_alert_query.fetch_firing_alerts(
        namespaces=_namespaces(),
        team=_team(),
    )
    return prometheus_terminal_job_alerts.confirm_failures(alerts)


def _consecutive_failure_threshold() -> int:
    """Return the number of failed scheduled checks required for an outage alert."""

    return positive_int_env(
        "PROMETHEUS_ALERT_CONSECUTIVE_FAILURES",
        3,
        blank_as_missing=True,
    )


def _recovery_confirmation_threshold() -> int:
    """Return successful missing-series polls required before sending recovery."""

    return positive_int_env(
        "PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS",
        3,
        blank_as_missing=True,
    )


def _fetch_failure_count(state: dict[str, Any]) -> int:
    """Return the persisted consecutive scoped-query failure count."""

    payload = state.get(_FETCH_STATE_KEY)
    if not isinstance(payload, dict):
        return 0
    count = payload.get("consecutive_failures")
    return count if isinstance(count, int) and not isinstance(count, bool) and count > 0 else 0


def _set_fetch_failure_count(state: dict[str, Any], count: int) -> None:
    """Persist or clear the scoped-query failure streak in shared state."""

    if count > 0:
        state[_FETCH_STATE_KEY] = {"consecutive_failures": count}
    else:
        state.pop(_FETCH_STATE_KEY, None)


def _confirmed_recoveries(
    state: dict[str, Any],
    *,
    current: set[tuple[str, str]],
    previous: set[tuple[str, str]],
) -> tuple[set[tuple[str, str]], bool]:
    """Debounce recoveries across transient empty or incomplete Prometheus reads."""

    raw_candidates = state.get(_RECOVERY_STATE_KEY)
    candidates = (
        {
            key: value
            for key, value in raw_candidates.items()
            if isinstance(key, str)
            and isinstance(value, int)
            and not isinstance(value, bool)
            and value > 0
        }
        if isinstance(raw_candidates, dict)
        else {}
    )
    missing = {
        identity
        for identity in previous - current
        if not prometheus_terminal_job_alerts.is_terminal_failure(identity[1])
    }
    missing_by_key = {
        resource_key(
            namespace, prometheus_alert_contract.ALERT_RESOURCE_TYPE, resource_name
        ): (
            namespace,
            resource_name,
        )
        for namespace, resource_name in missing
    }
    next_candidates: dict[str, int] = {}
    confirmed: set[tuple[str, str]] = set()
    threshold = _recovery_confirmation_threshold()
    for key, identity in missing_by_key.items():
        count = candidates.get(key, 0) + 1
        if count >= threshold:
            confirmed.add(identity)
        else:
            next_candidates[key] = count

    changed = candidates != next_candidates
    if next_candidates:
        state[_RECOVERY_STATE_KEY] = next_candidates
    else:
        state.pop(_RECOVERY_STATE_KEY, None)
    return confirmed, changed


def _pending_terminal_alerts(
    current: dict[tuple[str, str], dict[str, Any]], state: dict[str, Any]
) -> bool:
    """Retain verified UID failures until accepted, even after their metric disappears."""
    original = state.get(_TERMINAL_PENDING_KEY, {})
    if not isinstance(original, dict):
        raise ValueError("Terminal pending notification state is invalid")
    pending = json.loads(json.dumps(original))
    for identity, alert in current.items():
        if prometheus_terminal_job_alerts.is_terminal_failure(identity[1]) and alert.get(
            "labels", {}
        ).get("job_uid"):
            key = resource_key(
                identity[0], prometheus_alert_contract.ALERT_RESOURCE_TYPE, identity[1]
            )
            pending.setdefault(key, json.loads(json.dumps(alert)))
    for key, alert in list(pending.items()):
        if (
            not isinstance(alert, dict)
            or failure_target(alert) is None
            or alert.get("labels", {}).get("alertname") != "IHVBatchJobFailed"
            or not isinstance(alert.get("labels", {}).get("job_uid"), str)
            or not alert["labels"]["job_uid"]
        ):
            raise ValueError("Terminal pending notification identity is invalid")
        namespace, name = prometheus_alert_contract.alert_series_key(alert)
        if key != resource_key(namespace, prometheus_alert_contract.ALERT_RESOURCE_TYPE, name):
            raise ValueError("Terminal pending notification key differs from its UID")
        if (
            previous_status(
                state,
                namespace=namespace,
                resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                resource_name=name,
            )
            == STATUS_FAILING
        ):
            del pending[key]
        else:
            current[namespace, name] = alert
    changed = pending != original
    if changed:
        if pending:
            state[_TERMINAL_PENDING_KEY] = pending
        else:
            state.pop(_TERMINAL_PENDING_KEY, None)
    return changed


def _send_transition(
    *,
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

    alert_namespace = namespace or _namespace()
    transition = AlertTransition(
        resource_type=resource_type,
        resource_name=resource_name,
        namespace=alert_namespace,
        status=status,
        reason=reason,
        details_file=details_file,
        state_owner_namespace=_namespace(),
        state_owner_resource_type="cronjob",
        state_owner_resource_name=_state_owner_name(),
    )
    if details is not None:
        return _send_transition_with_json_details(transition, details)
    return send_transition(transition)


def _validate_delivery() -> int:
    """Send an explicit failure/recovery pair without changing production alert state."""

    return _send_delivery_validation_pair(
        AlertTransition(
            resource_type="prometheus-alert-validation",
            resource_name="intentional-delivery-test",
            namespace=_namespace(),
            reason="Intentional SMTP delivery validation; no production alert fired.",
        ),
        AlertTransition(
            resource_type="prometheus-alert-validation",
            resource_name="intentional-delivery-test",
            namespace=_namespace(),
            status=STATUS_OK,
            reason="Intentional SMTP delivery validation completed successfully.",
        ),
    )


def _record_query_outage(
    store: KubernetesAnnotationStateStore, state: dict[str, Any], exc: Exception
) -> int:
    """Persist repeated outages and report their transition through the shared sender."""

    failure_count = _fetch_failure_count(state) + 1
    failure_threshold = _consecutive_failure_threshold()
    _set_fetch_failure_count(state, failure_count)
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
            namespace=_namespace(),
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


def _terminal_alerts_during_outage(
    error: Exception, *, namespaces: tuple[str, ...]
) -> list[dict[str, Any]]:
    """Confirm only owned terminal Job failures from the available query data."""

    if not isinstance(error, prometheus_alert_query.PrometheusAlertQueryUnavailable):
        return []
    available = prometheus_alert_contract.firing_alerts(
        error.alerts, namespaces=namespaces, team=_team()
    )
    candidates = [
        alert
        for alert in available.values()
        if alert.get("labels", {}).get("alertname") == "IHVBatchJobFailed"
    ]
    try:
        return prometheus_terminal_job_alerts.confirm_failures(candidates)
    except Exception as exc:
        print(
            f"WARNING: Terminal Job confirmation unavailable during Prometheus outage: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return []


def run_bridge() -> int:
    """Reconcile Prometheus firing state into transition-aware SMTP notifications."""

    store = _state_store()
    state = store.load()
    outage: Exception | None = None
    namespaces: tuple[str, ...] = ()
    try:
        namespaces = _namespaces()
        alerts = _fetch_alerts()
    except Exception as exc:
        outage = exc
        if not namespaces:
            return _record_query_outage(store, state, exc)
        alerts = _terminal_alerts_during_outage(exc, namespaces=namespaces)

    if outage is None:
        if _fetch_failure_count(state):
            _set_fetch_failure_count(state, 0)
            store.write(state)

        if (
            previous_status(
                state,
                namespace=_namespace(),
                resource_type=BRIDGE_RESOURCE_TYPE,
                resource_name=BRIDGE_RESOURCE_NAME,
            )
            == STATUS_FAILING
        ):
            _send_transition(
                resource_type=BRIDGE_RESOURCE_TYPE,
                resource_name=BRIDGE_RESOURCE_NAME,
                status=STATUS_OK,
                reason="The scoped Prometheus alert query is readable again.",
            )
            state = store.load()

    current = prometheus_alert_contract.firing_alerts(
        alerts,
        namespaces=namespaces,
        team=_team(),
    )
    if _pending_terminal_alerts(current, state):
        store.write(state)
    outage_result = 0
    capture_enabled = text_env("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES") == "1"
    if outage is not None:
        outage_result = _record_query_outage(store, state, outage)
        if not current and not capture_enabled:
            return outage_result
        state = store.load()

    capture_failed = False
    if capture_enabled:
        controller_events = None
        if "ihv-cenic" in namespaces and _team() == DEFAULT_TEAM:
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
    previous = prometheus_alert_contract.previous_firing_alerts(
        state,
        namespaces=namespaces,
    )
    recoveries: set[tuple[str, str]] = set()
    if outage is None:
        recoveries, recovery_state_changed = _confirmed_recoveries(
            state,
            current=set(current),
            previous=previous,
        )
        if recoveries:
            try:
                recoveries = prometheus_alert_query.confirm_resolved_alerts(
                    recoveries, namespaces=namespaces, team=_team()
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
        (identity, current[identity]) for identity in sorted(current.keys() - previous)
    ]
    for (namespace, resource_name), alert in new_alerts:
        _send_transition(
            namespace=namespace,
            resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
            resource_name=resource_name,
            status=STATUS_FAILING,
            reason=prometheus_alert_contract.alert_reason(alert),
            details=alert,
        )
    for namespace, resource_name in sorted(recoveries):
        _send_transition(
            namespace=namespace,
            resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
            resource_name=resource_name,
            status=STATUS_OK,
            reason="The Prometheus alert is no longer firing.",
        )

    state = store.load()
    if _pending_terminal_alerts({}, state):
        store.write(state)

    if outage is None:
        print(f"Prometheus email bridge reconciled {len(current)} firing IHV alert series.")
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
