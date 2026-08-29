#!/usr/bin/env python3
"""Monitor Prometheus, Alertmanager, IHV rule evaluation, and email-bridge freshness."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import tempfile
from typing import Callable, Sequence
from urllib.parse import urlencode
import urllib.request

from scripts.environment import positive_float_env
from scripts.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    load_state,
    previous_status,
    write_state,
)
from scripts import send_k8s_failure_alert


DEFAULT_PROMETHEUS_HEALTH_URL = "https://prometheus.nrp-nautilus.io/-/healthy"
DEFAULT_PROMETHEUS_QUERY_URL = "https://prometheus.nrp-nautilus.io/api/v1/query"
DEFAULT_ALERTMANAGER_HEALTH_URL = "https://alertmanager.nrp-nautilus.io/-/healthy"
DEFAULT_RULE_EVALUATION_QUERY = (
    "max(time() - prometheus_rule_group_last_evaluation_timestamp_seconds"
    '{rule_group=~".*ihv.*"})'
)
DEFAULT_RULE_FAILURE_QUERY = (
    'sum(increase(prometheus_rule_evaluation_failures_total{rule_group=~".*ihv.*"}[5m]))'
)
DEFAULT_EMAIL_BRIDGE_AGE_QUERY = (
    "time() - max(kube_cronjob_status_last_successful_time"
    '{namespace="nrp-thingsboard",cronjob="ihv-prometheus-alert-email"})'
)
_CONFIRMATION_STATE_KEY = "external_cluster_monitor_transition_candidates"
_ALERT_NAMESPACE = "nrp-cluster"
_ALERT_RESOURCE_TYPE = "external-cluster-monitor"


@dataclass(frozen=True)
class ClusterMonitorConfig:
    """Hold external endpoints, deadlines, and durable local state."""

    prometheus_health_url: str
    prometheus_query_url: str
    alertmanager_health_url: str
    request_timeout_seconds: float
    rule_evaluation_max_age_seconds: float
    email_bridge_max_age_seconds: float
    failure_confirmations: int
    recovery_confirmations: int
    state_file: Path

    @classmethod
    def from_environment(cls) -> ClusterMonitorConfig:
        """Build validated settings from the LaunchAgent environment."""

        state_directory = Path(
            os.environ.get(
                "IHV_EXTERNAL_CLUSTER_MONITOR_STATE_DIRECTORY",
                str(Path.home() / "Library/Application Support/IHV"),
            )
        )
        return cls(
            prometheus_health_url=_setting(
                "IHV_EXTERNAL_PROMETHEUS_HEALTH_URL",
                DEFAULT_PROMETHEUS_HEALTH_URL,
            ),
            prometheus_query_url=_setting(
                "IHV_EXTERNAL_PROMETHEUS_QUERY_URL",
                DEFAULT_PROMETHEUS_QUERY_URL,
            ),
            alertmanager_health_url=_setting(
                "IHV_EXTERNAL_ALERTMANAGER_HEALTH_URL",
                DEFAULT_ALERTMANAGER_HEALTH_URL,
            ),
            request_timeout_seconds=positive_float_env(
                "IHV_EXTERNAL_MONITOR_TIMEOUT_SECONDS",
                10,
            ),
            rule_evaluation_max_age_seconds=positive_float_env(
                "IHV_EXTERNAL_RULE_EVALUATION_MAX_AGE_SECONDS",
                120,
            ),
            email_bridge_max_age_seconds=positive_float_env(
                "IHV_EXTERNAL_EMAIL_BRIDGE_MAX_AGE_SECONDS",
                420,
            ),
            failure_confirmations=_positive_int_setting(
                "IHV_EXTERNAL_FAILURE_CONFIRMATIONS",
                2,
            ),
            recovery_confirmations=_positive_int_setting(
                "IHV_EXTERNAL_RECOVERY_CONFIRMATIONS",
                3,
            ),
            state_file=state_directory / "external-cluster-monitor-alerts.json",
        )


@dataclass(frozen=True)
class CheckResult:
    """Represent one independently alertable external observation."""

    name: str
    ok: bool
    summary: str
    details: dict[str, object]


def _setting(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip() or default
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _positive_int_setting(name: str, default: int) -> int:
    """Return one positive integer environment setting."""

    value = int(os.environ.get(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


def _request_text(url: str, *, timeout_seconds: float) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "text/plain, application/json",
            "User-Agent": "ihv-external-cluster-monitor/1",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        return response.read().decode("utf-8", errors="replace").strip()


def _query_scalar(
    query_url: str,
    query: str,
    *,
    timeout_seconds: float,
) -> float:
    separator = "&" if "?" in query_url else "?"
    payload = json.loads(
        _request_text(
            f"{query_url}{separator}{urlencode({'query': query})}",
            timeout_seconds=timeout_seconds,
        )
    )
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise ValueError("Prometheus query did not return success")
    data = payload.get("data")
    result = data.get("result") if isinstance(data, dict) else None
    if not isinstance(result, list) or len(result) != 1:
        raise ValueError("Prometheus query did not return exactly one scalar sample")
    value = result[0].get("value") if isinstance(result[0], dict) else None
    if not isinstance(value, list) or len(value) < 2:
        raise ValueError("Prometheus scalar sample has no value")
    return float(value[1])


def _observation(
    name: str,
    operation: Callable[[], tuple[bool, str, dict[str, object]]],
) -> CheckResult:
    try:
        ok, summary, details = operation()
        return CheckResult(name, ok, summary, details)
    except Exception as exc:
        return CheckResult(
            name,
            False,
            f"external check failed: {type(exc).__name__}: {exc}",
            {"error_type": type(exc).__name__, "error": str(exc)},
        )


def collect_checks(config: ClusterMonitorConfig) -> list[CheckResult]:
    """Observe both public health endpoints and Prometheus-owned freshness signals."""

    def endpoint_check(url: str, component: str) -> tuple[bool, str, dict[str, object]]:
        body = _request_text(url, timeout_seconds=config.request_timeout_seconds)
        return True, f"{component} public health endpoint is readable", {"body": body[:500]}

    def maximum_check(
        query: str,
        maximum: float,
        description: str,
    ) -> tuple[bool, str, dict[str, object]]:
        value = _query_scalar(
            config.prometheus_query_url,
            query,
            timeout_seconds=config.request_timeout_seconds,
        )
        return (
            value <= maximum,
            f"{description} is {value:.1f}s (limit {maximum:.0f}s)",
            {"value": value, "maximum": maximum, "query": query},
        )

    def failure_count_check() -> tuple[bool, str, dict[str, object]]:
        failures = _query_scalar(
            config.prometheus_query_url,
            DEFAULT_RULE_FAILURE_QUERY,
            timeout_seconds=config.request_timeout_seconds,
        )
        return (
            failures == 0,
            f"IHV rule evaluation failures during the last five minutes: {failures:.0f}",
            {"failures": failures, "query": DEFAULT_RULE_FAILURE_QUERY},
        )

    return [
        _observation(
            "prometheus-health",
            lambda: endpoint_check(config.prometheus_health_url, "Prometheus"),
        ),
        _observation(
            "alertmanager-health",
            lambda: endpoint_check(config.alertmanager_health_url, "Alertmanager"),
        ),
        _observation(
            "ihv-rule-evaluation-freshness",
            lambda: maximum_check(
                DEFAULT_RULE_EVALUATION_QUERY,
                config.rule_evaluation_max_age_seconds,
                "oldest IHV rule-group evaluation",
            ),
        ),
        _observation("ihv-rule-evaluation-failures", failure_count_check),
        _observation(
            "prometheus-email-bridge-freshness",
            lambda: maximum_check(
                DEFAULT_EMAIL_BRIDGE_AGE_QUERY,
                config.email_bridge_max_age_seconds,
                "Prometheus email bridge last-success age",
            ),
        ),
    ]


def _configure_alert_environment() -> None:
    os.environ["FAILURE_ALERT_STATE_BACKEND"] = "file"
    os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] = "1"
    os.environ["SEND_RECOVERY_ALERTS"] = "1"
    os.environ.setdefault("POD_NAME", "ihv-mac-studio")
    os.environ.setdefault("ALERT_EMAIL_SUBJECT_PREFIX", "[IHV External Cluster]")


def _send_check(config: ClusterMonitorConfig, check: CheckResult) -> int:
    config.state_file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8") as details:
        json.dump(asdict(check), details, indent=2, sort_keys=True)
        details.write("\n")
        details.flush()
        return send_k8s_failure_alert.main(
            [
                "external-cluster-monitor",
                check.name,
                _ALERT_NAMESPACE,
                "--status",
                STATUS_OK if check.ok else STATUS_FAILING,
                "--reason",
                check.summary,
                "--exit-code",
                "0" if check.ok else "1",
                "--details-file",
                details.name,
                "--state-file",
                str(config.state_file),
            ]
        )


def _confirmed_transition_checks(
    config: ClusterMonitorConfig,
    checks: Sequence[CheckResult],
) -> list[CheckResult]:
    """Return checks whose observed transition has enough consecutive confirmations."""

    state = load_state(config.state_file)
    raw_candidates = state.get(_CONFIRMATION_STATE_KEY)
    candidates = raw_candidates if isinstance(raw_candidates, dict) else {}
    next_candidates: dict[str, dict[str, object]] = {}
    confirmed: list[CheckResult] = []

    for check in checks:
        observed_status = STATUS_OK if check.ok else STATUS_FAILING
        prior_status = previous_status(
            state,
            namespace=_ALERT_NAMESPACE,
            resource_type=_ALERT_RESOURCE_TYPE,
            resource_name=check.name,
        )
        if prior_status == observed_status or (not prior_status and check.ok):
            confirmed.append(check)
            continue

        candidate = candidates.get(check.name)
        count = (
            candidate.get("count", 0) + 1
            if isinstance(candidate, dict)
            and candidate.get("status") == observed_status
            and isinstance(candidate.get("count"), int)
            and not isinstance(candidate.get("count"), bool)
            and candidate.get("count", 0) > 0
            else 1
        )
        threshold = (
            config.recovery_confirmations
            if observed_status == STATUS_OK
            else config.failure_confirmations
        )
        if count >= threshold:
            confirmed.append(check)
        else:
            next_candidates[check.name] = {
                "status": observed_status,
                "count": count,
            }

    if next_candidates:
        state[_CONFIRMATION_STATE_KEY] = next_candidates
    else:
        state.pop(_CONFIRMATION_STATE_KEY, None)
    if candidates != next_candidates:
        config.state_file.parent.mkdir(parents=True, exist_ok=True)
        write_state(config.state_file, state)
    return confirmed


def _validate_delivery(config: ClusterMonitorConfig) -> int:
    with tempfile.TemporaryDirectory(prefix="ihv-external-cluster-monitor-") as directory:
        validation_config = ClusterMonitorConfig(
            **{
                **asdict(config),
                "state_file": Path(directory) / "state.json",
            }
        )
        failure = _send_check(
            validation_config,
            CheckResult(
                "alert-delivery-validation",
                False,
                "intentional external cluster-monitor failure validation",
                {"synthetic": True},
            ),
        )
        recovery = _send_check(
            validation_config,
            CheckResult(
                "alert-delivery-validation",
                True,
                "intentional external cluster-monitor recovery validation",
                {"synthetic": True},
            ),
        )
    return max(failure, recovery)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate-alert-delivery",
        action="store_true",
        help="send an isolated intentional failure and recovery pair",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one external observation and transition-alert each independent check."""

    args = _parse_args(argv)
    config = ClusterMonitorConfig.from_environment()
    _configure_alert_environment()
    if args.validate_alert_delivery:
        return _validate_delivery(config)
    checks = collect_checks(config)
    confirmed_checks = _confirmed_transition_checks(config, checks)
    sender_exit_code = max(
        (_send_check(config, check) for check in confirmed_checks),
        default=0,
    )
    print(
        json.dumps(
            {
                "healthy": all(check.ok for check in checks),
                "checks": [asdict(check) for check in checks],
            },
            sort_keys=True,
        )
    )
    return max(sender_exit_code, 0 if all(check.ok for check in checks) else 1)


if __name__ == "__main__":
    raise SystemExit(main())
