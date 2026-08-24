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
import urllib.request

from scripts.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    previous_status,
)
from scripts.k8s_failure_alert_state_kubernetes import KubernetesAnnotationStateStore
from scripts import send_k8s_failure_alert


DEFAULT_PROMETHEUS_ALERTS_URL = "https://prometheus.nrp-nautilus.io/api/v1/alerts"
DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_TEAM = "ihv"
DEFAULT_STATE_OWNER_NAME = "ihv-prometheus-alert-email"
ALERT_RESOURCE_TYPE = "prometheus-alert"
BRIDGE_RESOURCE_TYPE = "prometheus-alert-bridge"
BRIDGE_RESOURCE_NAME = "prometheus-api"
_IDENTITY_EXCLUDED_LABELS = frozenset({"alertname", "namespace", "severity", "team"})


def _setting(name: str, default: str) -> str:
    """Return one non-empty environment setting or its default."""

    return os.environ.get(name, "").strip() or default


def _namespace() -> str:
    return _setting("PROMETHEUS_ALERT_NAMESPACE", DEFAULT_NAMESPACE)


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
    """Fetch active alerts from the verified public Prometheus HTTPS API."""

    url = _setting("PROMETHEUS_ALERTS_URL", DEFAULT_PROMETHEUS_ALERTS_URL)
    timeout = float(_setting("PROMETHEUS_ALERT_TIMEOUT_SECONDS", "20"))
    if timeout <= 0:
        raise ValueError("PROMETHEUS_ALERT_TIMEOUT_SECONDS must be positive")
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "ihv-prometheus-email-bridge/1"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise ValueError("Prometheus alerts API did not return a successful response")
    data = payload.get("data")
    alerts = data.get("alerts") if isinstance(data, dict) else None
    if not isinstance(alerts, list):
        raise ValueError("Prometheus alerts API response did not contain an alerts list")
    return [alert for alert in alerts if isinstance(alert, dict)]


def _string_mapping(value: object) -> dict[str, str]:
    """Retain string keys and values from a Prometheus labels or annotations object."""

    if not isinstance(value, dict):
        return {}
    return {
        key: item
        for key, item in value.items()
        if isinstance(key, str) and isinstance(item, str)
    }


def _alert_resource_name(alert: dict[str, Any]) -> str:
    """Return a readable, stable identity for one Prometheus alert series."""

    labels = _string_mapping(alert.get("labels"))
    alert_name = labels.get("alertname", "unknown-alert")
    series_labels = [
        f"{key}={value}"
        for key, value in sorted(labels.items())
        if key not in _IDENTITY_EXCLUDED_LABELS
    ]
    return f"{alert_name}[{','.join(series_labels)}]" if series_labels else alert_name


def _firing_alerts(alerts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Select firing alerts owned by this namespace and team."""

    selected: dict[str, dict[str, Any]] = {}
    for alert in alerts:
        labels = _string_mapping(alert.get("labels"))
        if (
            alert.get("state") == "firing"
            and labels.get("namespace") == _namespace()
            and labels.get("team") == _team()
            and labels.get("alertname", "").startswith("IHV")
        ):
            selected[_alert_resource_name(alert)] = alert
    return selected


def _previous_firing_alerts(state: dict[str, Any]) -> set[str]:
    """Return Prometheus alert identities that were firing on the previous run."""

    resources = state.get("resources")
    if not isinstance(resources, dict):
        return set()
    return {
        record["resource_name"]
        for record in resources.values()
        if isinstance(record, dict)
        and record.get("namespace") == _namespace()
        and record.get("resource_type") == ALERT_RESOURCE_TYPE
        and record.get("status") == STATUS_FAILING
        and isinstance(record.get("resource_name"), str)
    }


def _alert_reason(alert: dict[str, Any]) -> str:
    """Return the rule-authored operator context used in the email body."""

    annotations = _string_mapping(alert.get("annotations"))
    summary = annotations.get("summary", "").strip()
    description = annotations.get("description", "").strip()
    if summary and description and summary != description:
        return f"{summary}: {description}"
    if summary or description:
        return summary or description
    return f"Prometheus alert {_alert_resource_name(alert)} is firing."


def _send_transition(
    *,
    resource_type: str,
    resource_name: str,
    status: str,
    reason: str,
    details_file: str = "",
) -> int:
    """Invoke the existing SMTP sender with a shared CronJob annotation owner."""

    argv = [
        resource_type,
        resource_name,
        _namespace(),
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

    state = _state_store().load()
    try:
        alerts = _fetch_alerts()
    except Exception as exc:
        with tempfile.TemporaryDirectory(prefix="ihv-prometheus-api-failure-") as temp_dir:
            details_path = Path(temp_dir) / "prometheus-api-error.txt"
            details_path.write_text(f"{type(exc).__name__}: {exc}\n", encoding="utf-8")
            transition_exit_code = _send_transition(
                resource_type=BRIDGE_RESOURCE_TYPE,
                resource_name=BRIDGE_RESOURCE_NAME,
                status=STATUS_FAILING,
                reason="The Prometheus alerts API could not be read.",
                details_file=str(details_path),
            )
        print(f"Prometheus alerts API unavailable: {exc}", file=sys.stderr)
        # The durable bridge state and transition email represent the upstream outage. Avoid
        # manufacturing a failed Job on every poll, while still propagating sender and state
        # errors.
        return transition_exit_code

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
            reason="The Prometheus alerts API is readable again.",
        )

    current = _firing_alerts(alerts)
    previous = _previous_firing_alerts(state)
    with tempfile.TemporaryDirectory(prefix="ihv-prometheus-alerts-") as temp_dir:
        for index, (resource_name, alert) in enumerate(sorted(current.items())):
            details_path = Path(temp_dir) / f"alert-{index}.json"
            _write_alert_details(details_path, alert)
            _send_transition(
                resource_type=ALERT_RESOURCE_TYPE,
                resource_name=resource_name,
                status=STATUS_FAILING,
                reason=_alert_reason(alert),
                details_file=str(details_path),
            )
        for resource_name in sorted(previous - current.keys()):
            _send_transition(
                resource_type=ALERT_RESOURCE_TYPE,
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
