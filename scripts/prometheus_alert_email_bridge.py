#!/usr/bin/env python3
"""Relay firing IHV Prometheus alerts through the shared SMTP alert harness."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

from scripts.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    previous_status,
    resource_key,
)
from scripts.k8s_failure_alert_state_kubernetes import KubernetesAnnotationStateStore
from scripts import prometheus_alert_contract
from scripts import prometheus_alert_query
from scripts import send_k8s_failure_alert


DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_NAMESPACES = ("nrp-thingsboard",)
DEFAULT_TEAM = "ihv"
DEFAULT_STATE_OWNER_NAME = "ihv-prometheus-alert-email"
BRIDGE_RESOURCE_TYPE = "prometheus-alert-bridge"
BRIDGE_RESOURCE_NAME = "prometheus-api"
_FETCH_STATE_KEY = "prometheus_alert_fetch"
_RECOVERY_STATE_KEY = "prometheus_alert_recovery_candidates"


def _setting(name: str, default: str) -> str:
    """Return one non-empty environment setting or its default."""

    return os.environ.get(name, "").strip() or default


def _namespace() -> str:
    return _setting("PROMETHEUS_ALERT_NAMESPACE", DEFAULT_NAMESPACE)


def _namespaces() -> tuple[str, ...]:
    """Return the nonempty, de-duplicated alert namespaces in configured order."""

    configured = _setting(
        "PROMETHEUS_ALERT_NAMESPACES",
        ",".join(DEFAULT_NAMESPACES),
    )
    namespaces = tuple(
        dict.fromkeys(value.strip() for value in configured.split(",") if value.strip())
    )
    if not namespaces:
        raise ValueError("PROMETHEUS_ALERT_NAMESPACES must contain at least one namespace")
    return namespaces


def _team() -> str:
    return _setting("PROMETHEUS_ALERT_TEAM", DEFAULT_TEAM)


def _state_owner_name() -> str:
    return _setting("PROMETHEUS_ALERT_STATE_OWNER", DEFAULT_STATE_OWNER_NAME)


def _state_store() -> KubernetesAnnotationStateStore:
    """Return the CronJob-backed shared transition-state store."""

    return KubernetesAnnotationStateStore.from_environment(
        namespace=_namespace(),
        resource_type="cronjob",
        resource_name=_state_owner_name(),
    )


def _fetch_alerts() -> list[dict[str, Any]]:
    """Fetch firing IHV alerts through the bounded scoped-query owner."""

    return prometheus_alert_query.fetch_firing_alerts(
        namespaces=_namespaces(),
        team=_team(),
    )


def _consecutive_failure_threshold() -> int:
    """Return the number of failed scheduled checks required for an outage alert."""

    value = int(_setting("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES", "3"))
    if value < 1:
        raise ValueError("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES must be positive")
    return value


def _recovery_confirmation_threshold() -> int:
    """Return successful missing-series polls required before sending recovery."""

    value = int(_setting("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "3"))
    if value < 1:
        raise ValueError("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS must be positive")
    return value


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
    missing = previous - current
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


def _send_transition(
    *,
    namespace: str | None = None,
    resource_type: str,
    resource_name: str,
    status: str,
    reason: str,
    details_file: str = "",
) -> int:
    """Invoke the existing SMTP sender with a shared CronJob annotation owner."""

    alert_namespace = namespace or _namespace()
    argv = [
        resource_type,
        resource_name,
        alert_namespace,
        "--status",
        status,
        "--reason",
        reason,
        "--state-owner-namespace",
        _namespace(),
        "--state-owner-resource-type",
        "cronjob",
        "--state-owner-resource-name",
        _state_owner_name(),
    ]
    if details_file:
        argv.extend(["--details-file", details_file])
    return send_k8s_failure_alert.main(argv)


def _write_alert_details(path: Path, alert: dict[str, Any]) -> None:
    """Persist one bounded Prometheus API record for the existing email renderer."""

    path.write_text(
        json.dumps(alert, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )


def _validate_delivery() -> int:
    """Send an explicit failure/recovery pair without changing production alert state."""

    previous_backend = os.environ.get("FAILURE_ALERT_STATE_BACKEND")
    os.environ["FAILURE_ALERT_STATE_BACKEND"] = "file"
    try:
        with tempfile.TemporaryDirectory(
            prefix="ihv-prometheus-email-validation-"
        ) as temp_dir:
            state_file = str(Path(temp_dir) / "state.json")
            base = [
                "prometheus-alert-validation",
                "intentional-delivery-test",
                _namespace(),
                "--state-file",
                state_file,
            ]
            failure = send_k8s_failure_alert.main(
                [
                    *base,
                    "--reason",
                    "Intentional SMTP delivery validation; no production alert fired.",
                ]
            )
            recovery = send_k8s_failure_alert.main(
                [
                    *base,
                    "--status",
                    STATUS_OK,
                    "--reason",
                    "Intentional SMTP delivery validation completed successfully.",
                ]
            )
            return max(failure, recovery)
    finally:
        if previous_backend is None:
            os.environ.pop("FAILURE_ALERT_STATE_BACKEND", None)
        else:
            os.environ["FAILURE_ALERT_STATE_BACKEND"] = previous_backend


def run_bridge() -> int:
    """Reconcile Prometheus firing state into transition-aware SMTP notifications."""

    store = _state_store()
    state = store.load()
    try:
        alerts = _fetch_alerts()
    except Exception as exc:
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
            "Prometheus alert query unavailable after "
            f"{failure_count} consecutive checks: {exc}",
            file=sys.stderr,
        )
        # The durable bridge state and transition email represent the upstream outage. Avoid
        # manufacturing a failed Job on every poll, while still propagating sender and state
        # errors.
        return transition_exit_code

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

    namespaces = _namespaces()
    current = prometheus_alert_contract.firing_alerts(
        alerts,
        namespaces=namespaces,
        team=_team(),
    )
    previous = prometheus_alert_contract.previous_firing_alerts(
        state,
        namespaces=namespaces,
    )
    recoveries, recovery_state_changed = _confirmed_recoveries(
        state,
        current=set(current),
        previous=previous,
    )
    if recovery_state_changed:
        store.write(state)
    with tempfile.TemporaryDirectory(prefix="ihv-prometheus-alerts-") as temp_dir:
        new_alerts = [
            (identity, current[identity]) for identity in sorted(current.keys() - previous)
        ]
        for index, ((namespace, resource_name), alert) in enumerate(new_alerts):
            details_path = Path(temp_dir) / f"alert-{index}.json"
            _write_alert_details(details_path, alert)
            _send_transition(
                namespace=namespace,
                resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                resource_name=resource_name,
                status=STATUS_FAILING,
                reason=prometheus_alert_contract.alert_reason(alert),
                details_file=str(details_path),
            )
        for namespace, resource_name in sorted(recoveries):
            _send_transition(
                namespace=namespace,
                resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                resource_name=resource_name,
                status=STATUS_OK,
                reason="The Prometheus alert is no longer firing.",
            )

    print(f"Prometheus email bridge reconciled {len(current)} firing IHV alert series.")
    return 0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate-delivery",
        action="store_true",
        help="send a clearly labeled SMTP failure/recovery validation pair",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the production bridge or its explicit delivery validation."""

    args = _parse_args(argv)
    return _validate_delivery() if args.validate_delivery else run_bridge()


if __name__ == "__main__":
    raise SystemExit(main())
