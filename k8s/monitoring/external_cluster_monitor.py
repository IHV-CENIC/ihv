#!/usr/bin/env python3
"""Monitor Prometheus, Alertmanager, IHV rule evaluation, and email-bridge freshness."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
from typing import Callable, Sequence
import urllib.error
import urllib.request

from common.io import prometheus
from common.config.environment import positive_float_env, positive_int_env, required_text_env
from k8s.alerting.state import (
    STATUS_FAILING,
    STATUS_OK,
    load_state,
    previous_status,
    write_state,
)
from k8s.monitoring.monitor_checks import (
    CheckResult,
    send_check,
    send_check_delivery_validation_pair,
)
from k8s.alerting.monitor import (
    configure_file_alert_environment as _configure_file_alert_environment,
    delivery_validation_requested as _delivery_validation_requested,
)


DEFAULT_PROMETHEUS_HEALTH_URL = "https://prometheus.nrp-nautilus.io/-/healthy"
DEFAULT_PROMETHEUS_QUERY_URL = "https://prometheus.nrp-nautilus.io/api/v1/query"
DEFAULT_RULE_EVALUATION_QUERY = (
    "max(time() - prometheus_rule_group_last_evaluation_timestamp_seconds"
    '{rule_group=~".*ihv.*"})'
)
DEFAULT_RULE_FAILURE_QUERY = (
    'sum(increase(prometheus_rule_evaluation_failures_total{rule_group=~".*ihv.*"}[5m]))'
)
DEFAULT_EMAIL_BRIDGE_AGE_QUERY = (
    "time() - max(max_over_time(kube_cronjob_status_last_successful_time"
    '{namespace="nrp-thingsboard",cronjob="ihv-prometheus-alert-email"}[5m]))'
)
# NRP kube-state-metrics has gaps of up to an hour. Then the bridge age and the Alertmanager
# readiness series are missing, although the bridge and Alertmanager run. This query tells such
# a gap from a missing workload: it returns no sample only while kube-state-metrics is silent.
DEFAULT_KUBE_STATE_PRESENCE_QUERY = 'count(kube_pod_info{namespace="monitoring"})'
_CONFIRMATION_STATE_KEY = "external_cluster_monitor_transition_candidates"
_USER_AGENT = "ihv-external-cluster-monitor/1"
_ALERT_NAMESPACE = "nrp-cluster"
_ALERT_RESOURCE_TYPE = "external-cluster-monitor"
_DERIVED_ALERTMANAGER_FAILURE_CONFIRMATIONS = 7
_QUERY_TIMEOUT_ALERT = "prometheus-query-timeout"
_SHARED_PROMETHEUS_CHECKS = {
    "ihv-rule-evaluation-freshness",
    "ihv-rule-evaluation-failures",
    "prometheus-email-bridge-freshness",
}


@dataclass(frozen=True)
class ClusterMonitorConfig:
    """Hold external endpoints, deadlines, and durable local state."""

    prometheus_health_url: str
    prometheus_query_url: str
    alertmanager_health_url: str | None
    request_timeout_seconds: float
    rule_evaluation_max_age_seconds: float
    email_bridge_max_age_seconds: float
    failure_confirmations: int
    recovery_confirmations: int
    state_file: Path
    alertmanager_expected_replicas: int = 3
    alertmanager_max_sample_age_seconds: float = 120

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
            prometheus_health_url=required_text_env(
                "IHV_EXTERNAL_PROMETHEUS_HEALTH_URL",
                DEFAULT_PROMETHEUS_HEALTH_URL,
            ),
            prometheus_query_url=required_text_env(
                "IHV_EXTERNAL_PROMETHEUS_QUERY_URL",
                DEFAULT_PROMETHEUS_QUERY_URL,
            ),
            alertmanager_health_url=(
                required_text_env("IHV_EXTERNAL_ALERTMANAGER_HEALTH_URL")
                if "IHV_EXTERNAL_ALERTMANAGER_HEALTH_URL" in os.environ
                else None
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
            failure_confirmations=positive_int_env(
                "IHV_EXTERNAL_FAILURE_CONFIRMATIONS",
                2,
            ),
            recovery_confirmations=positive_int_env(
                "IHV_EXTERNAL_RECOVERY_CONFIRMATIONS",
                3,
            ),
            state_file=state_directory / "external-cluster-monitor-alerts.json",
            alertmanager_expected_replicas=positive_int_env(
                "IHV_EXTERNAL_ALERTMANAGER_EXPECTED_REPLICAS", 3
            ),
            alertmanager_max_sample_age_seconds=positive_float_env(
                "IHV_EXTERNAL_ALERTMANAGER_MAX_SAMPLE_AGE_SECONDS", 120
            ),
        )


def _request_text(url: str, *, timeout_seconds: float) -> str:
    """Read one health endpoint as text within a bounded timeout.

    The monitor runs outside the cluster it watches, so every request is bounded and
    identifies itself, which keeps a stalled cluster from stalling the monitor. The
    Prometheus queries send the same User-Agent through ``common.io.prometheus``.
    """

    request = urllib.request.Request(
        url,
        headers={
            "Accept": "text/plain, application/json",
            "User-Agent": _USER_AGENT,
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
    """Run one Prometheus query and read its single scalar result.

    Args:
        query_url: Prometheus instant-query URL.
        query: PromQL expression returning one value.
        timeout_seconds: Request timeout.

    Returns:
        The scalar the query returned.

    Raises:
        ValueError: If the response holds no usable scalar.
    """

    answer = prometheus.get_answer(
        query_url,
        [("query", query)],
        user_agent=_USER_AGENT,
        timeout_seconds=timeout_seconds,
    )
    result = prometheus.instant_vector(prometheus.complete_answer(answer))
    if len(result) != 1:
        raise ValueError("Prometheus query did not return exactly one scalar sample")
    value = result[0].get("value") if isinstance(result[0], dict) else None
    if not isinstance(value, list) or len(value) != 2 or not isinstance(value[1], str):
        raise ValueError("Prometheus scalar sample has no value")
    if (
        isinstance(value[0], bool)
        or not isinstance(value[0], (int, float))
        or not math.isfinite(value[0])
    ):
        raise ValueError("Prometheus scalar sample has an invalid timestamp")
    scalar = float(value[1])
    if not math.isfinite(scalar):
        raise ValueError("Prometheus scalar sample is not finite")
    return scalar


def _kube_state_metrics_present(config: ClusterMonitorConfig) -> bool:
    """Return whether kube-state-metrics answers, so a missing series means a missing object.

    Args:
        config: Prometheus query URL and request timeout.

    Returns:
        False only when the presence query returns no sample.
    """

    try:
        _query_scalar(
            config.prometheus_query_url,
            DEFAULT_KUBE_STATE_PRESENCE_QUERY,
            timeout_seconds=config.request_timeout_seconds,
        )
    except ValueError:
        return False
    return True


def _alertmanager_readiness_query(
    config: ClusterMonitorConfig, *, readiness: bool = True
) -> str:
    """Require the complete replica inventory to have fresh ready and process samples.

    Args:
        config: Expected replica count and maximum sample age.
        readiness: Whether to require the kube-state-metrics readiness series too. Without
            it, the query judges the fresh process scrapes alone.

    Returns:
        A PromQL expression that is 1 when every replica passes and 0 otherwise.
    """

    replicas = config.alertmanager_expected_replicas
    maximum_age = config.alertmanager_max_sample_age_seconds
    if replicas < 1 or not math.isfinite(maximum_age) or maximum_age <= 0:
        raise ValueError("Alertmanager readiness settings must be positive and finite")
    process = 'up{namespace="monitoring",service="alertmanager-main",container="alertmanager"}'
    ready = (
        'kube_pod_status_ready{namespace="monitoring",'
        'pod=~"alertmanager-main-[0-9]+",condition="true"}'
    )

    def fresh(source: str) -> str:
        age = f"(time() - timestamp({source}))"
        return f"({source} and ({age} >= 0) and ({age} <= {maximum_age}))"

    processes = f"min by (pod) ({process})"
    fresh_processes = f"(min by (pod) ({fresh(process)}) == 1)"
    series_list: tuple[str, ...]
    if not readiness:
        series_list = (processes, fresh_processes)
    else:
        series_list = (
            processes,
            f"min by (pod) ({ready})",
            f"{fresh_processes} and on (pod) (min by (pod) ({fresh(ready)}) == 1)",
        )
    return " * ".join(
        f"((count({series}) or vector(0)) == bool {replicas})" for series in series_list
    )


def _alertmanager_readiness_check(
    config: ClusterMonitorConfig,
) -> tuple[bool, str, dict[str, object]]:
    """Read readiness and process health from the public Prometheus API, failing closed."""

    query = _alertmanager_readiness_query(config)
    value = _query_scalar(
        config.prometheus_query_url, query, timeout_seconds=config.request_timeout_seconds
    )
    summary = "Alertmanager replica readiness and fresh process scrapes "
    readiness_observed = True
    if value != 1 and not _kube_state_metrics_present(config):
        # kube-state-metrics is silent, so readiness is unknown: judge the scrapes alone.
        readiness_observed = False
        query = _alertmanager_readiness_query(config, readiness=False)
        value = _query_scalar(
            config.prometheus_query_url, query, timeout_seconds=config.request_timeout_seconds
        )
        summary = "Alertmanager fresh process scrapes, with readiness unobserved, "
    return (
        value == 1,
        summary + ("pass" if value == 1 else "fail"),
        {
            "source": "prometheus-replica-readiness",
            "expected_replicas": config.alertmanager_expected_replicas,
            "maximum_sample_age_seconds": config.alertmanager_max_sample_age_seconds,
            "readiness_observed": readiness_observed,
            "value": value,
            "query": query,
        },
    )


def _observation(
    name: str,
    operation: Callable[[], tuple[bool, str, dict[str, object]]],
) -> CheckResult:
    """Run one check and turn any failure into a failing result.

    A check that raises must still be reported, because an unreachable cluster is
    exactly the condition this monitor exists to alert on.

    Args:
        name: Check name used as the alert resource.
        operation: Callable returning the outcome, summary, and details.

    Returns:
        The check result, failing when the operation raised.
    """

    try:
        ok, summary, details = operation()
        return CheckResult(name, ok, summary, details)
    except Exception as exc:
        transport_error = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        timed_out = isinstance(transport_error, TimeoutError)
        return CheckResult(
            name,
            False,
            f"external check failed: {type(exc).__name__}: {exc}",
            {"error_type": type(exc).__name__, "error": str(exc), "timed_out": timed_out},
        )


def collect_checks(config: ClusterMonitorConfig) -> list[CheckResult]:
    """Observe service health and Prometheus-owned readiness and freshness signals."""

    def endpoint_check(url: str, component: str) -> tuple[bool, str, dict[str, object]]:
        """Check that one public health endpoint answers, keeping a bounded excerpt."""

        body = _request_text(url, timeout_seconds=config.request_timeout_seconds)
        if component == "Alertmanager" and body != "OK":
            return False, "Alertmanager health response is not OK", {"body": body[:500]}
        return True, f"{component} public health endpoint is readable", {"body": body[:500]}

    def maximum_check(
        query: str,
        maximum: float,
        description: str,
    ) -> tuple[bool, str, dict[str, object]]:
        """Check that one queried value stays at or below its ceiling."""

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

    def bridge_freshness_check() -> tuple[bool, str, dict[str, object]]:
        """Check the bridge's last-success age, or leave it unobserved in a metrics gap."""

        try:
            return maximum_check(
                DEFAULT_EMAIL_BRIDGE_AGE_QUERY,
                config.email_bridge_max_age_seconds,
                "Prometheus email bridge last-success age",
            )
        except ValueError:
            if _kube_state_metrics_present(config):
                raise
        return (
            True,
            "Prometheus email bridge freshness is unobserved: kube-state-metrics is silent",
            {"unobserved": True, "query": DEFAULT_KUBE_STATE_PRESENCE_QUERY},
        )

    def failure_count_check() -> tuple[bool, str, dict[str, object]]:
        """Check that no Prometheus rule group is failing to evaluate."""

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
            lambda: (
                endpoint_check(config.alertmanager_health_url, "Alertmanager")
                if config.alertmanager_health_url is not None
                else _alertmanager_readiness_check(config)
            ),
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
        _observation("prometheus-email-bridge-freshness", bridge_freshness_check),
    ]


def _notification_checks(checks: Sequence[CheckResult]) -> list[CheckResult]:
    """Report timeouts once while leaving unreadable metric states unobserved.

    A check marked ``unobserved`` keeps its alert state: it neither fails nor recovers.
    """
    checks = [check for check in checks if check.details.get("unobserved") is not True]
    query_checks = [check for check in checks if check.name in _SHARED_PROMETHEUS_CHECKS]
    timed_out = [
        check.name for check in query_checks if check.details.get("timed_out") is True
    ]
    if timed_out:
        timeout = CheckResult(
            _QUERY_TIMEOUT_ALERT,
            False,
            "Prometheus queries timed out for " + ", ".join(timed_out),
            {"timed_out_checks": timed_out},
        )
        return [check for check in checks if check.name not in timed_out] + [timeout]

    if {check.name for check in query_checks} == _SHARED_PROMETHEUS_CHECKS and all(
        "error_type" not in check.details for check in query_checks
    ):
        return [
            *checks,
            CheckResult(_QUERY_TIMEOUT_ALERT, True, "Prometheus queries answered", {}),
        ]
    return list(checks)


def _send_check(config: ClusterMonitorConfig, check: CheckResult) -> int:
    """Report one check outcome through the shared alert transition boundary.

    Report each alert resource through the same durable transition state.
    """

    config.state_file.parent.mkdir(parents=True, exist_ok=True)
    return send_check(
        check,
        resource_type=_ALERT_RESOURCE_TYPE,
        namespace=_ALERT_NAMESPACE,
        state_file=config.state_file,
    )


def _confirmed_transition_checks(
    config: ClusterMonitorConfig,
    checks: Sequence[CheckResult],
) -> list[CheckResult]:
    """Return checks whose observed transition has enough consecutive confirmations.

    Continue a pending count only for the same status and a positive integer count.
    Missing or invalid counts, including booleans, start again at one.
    """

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
        count = 1
        if isinstance(candidate, dict) and candidate.get("status") == observed_status:
            previous_count = candidate.get("count")
            if (
                isinstance(previous_count, int)
                and not isinstance(previous_count, bool)
                and previous_count > 0
            ):
                count = previous_count + 1
        threshold = (
            config.recovery_confirmations
            if observed_status == STATUS_OK
            else config.failure_confirmations
        )
        if (
            observed_status == STATUS_FAILING
            and check.name == "alertmanager-health"
            and config.alertmanager_health_url is None
        ):
            threshold = max(threshold, _DERIVED_ALERTMANAGER_FAILURE_CONFIRMATIONS)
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


def _validate_delivery() -> int:
    """Send the external monitor's isolated intentional failure/recovery pair."""

    return send_check_delivery_validation_pair(
        resource_type=_ALERT_RESOURCE_TYPE,
        namespace=_ALERT_NAMESPACE,
        failure_reason="intentional external cluster-monitor failure validation",
        recovery_reason="intentional external cluster-monitor recovery validation",
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run one external observation and transition-alert each independent check.

    Args:
        argv: Optional command arguments; process arguments are used when omitted.

    Returns:
        The greatest sender or health failure status, or zero when every check is healthy.
    """

    validate_alert_delivery = _delivery_validation_requested(
        argv,
        description=__doc__,
        option="--validate-alert-delivery",
        help_text="send an isolated intentional failure and recovery pair",
    )
    config = ClusterMonitorConfig.from_environment()
    _configure_file_alert_environment(
        notifications_enabled=True,
        pod_name="ihv-mac-studio",
        subject_prefix="[IHV][External Cluster]",
    )
    if validate_alert_delivery:
        return _validate_delivery()
    checks = collect_checks(config)
    confirmed_checks = _confirmed_transition_checks(config, _notification_checks(checks))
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
