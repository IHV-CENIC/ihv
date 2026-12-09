"""Fetch narrowly scoped firing Prometheus alerts with bounded retries."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
import json
import os
import re
import sys
import time
from typing import Any, Sequence
from urllib.parse import urlencode
import urllib.request

from common.config.environment import (
    comma_separated_env,
    positive_float_env,
    positive_int_env,
    text_env,
)
from k8s.monitoring import prometheus_alert_contract
from k8s.monitoring.prometheus_alert_scope import AlertScope


DEFAULT_QUERY_URL = "https://prometheus.nrp-nautilus.io/api/v1/query"
DEFAULT_RULES_URL = "https://prometheus.nrp-nautilus.io/api/v1/rules"


class PrometheusAlertQueryUnavailable(RuntimeError):
    """Carry positive observations from an incomplete scoped poll."""

    def __init__(self, message: str, alerts: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.alerts = alerts


@dataclass(frozen=True)
class PrometheusAlertQuerySettings:
    """Hold the scoped Prometheus query and bounded retry settings."""

    query_url: str
    rules_url: str
    query: str
    rule_matcher: str
    timeout_seconds: float
    attempts: int
    retry_delay_seconds: float
    sources: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_environment(cls, scope: AlertScope) -> PrometheusAlertQuerySettings:
        """Build validated settings for one alert scope.

        Args:
            scope: Monitored namespaces, team, and bridge CronJob of this run.

        Returns:
            The query and retry settings.

        Raises:
            ValueError: If the scope names no namespace or a setting is invalid.
        """

        scope.require_namespaces()
        query = os.environ.get("PROMETHEUS_ALERT_QUERY", "").strip() or scoped_alert_query(
            scope
        )
        # Generic cross-namespace rules inherit ``namespace`` from their result series, so
        # the rule definition itself has no static namespace label. Team ownership remains a
        # narrow rule-endpoint selector; the instant ALERTS query and contract enforce the
        # monitored namespace set before delivery.
        rule_matcher = f"{{team={json.dumps(scope.team)}}}"
        timeout_seconds = positive_float_env(
            "PROMETHEUS_ALERT_TIMEOUT_SECONDS",
            10,
            blank_as_missing=True,
        )
        query_urls = comma_separated_env("PROMETHEUS_ALERT_QUERY_URLS", ())
        rules_urls = comma_separated_env("PROMETHEUS_ALERT_RULES_URLS", ())
        if len(query_urls) != len(rules_urls) or len(query_urls) > 4:
            raise ValueError("Supply at most four matching Prometheus query and rule URLs")
        return cls(
            query_url=text_env("PROMETHEUS_ALERT_QUERY_URL", DEFAULT_QUERY_URL),
            rules_url=text_env("PROMETHEUS_ALERT_RULES_URL", DEFAULT_RULES_URL),
            query=query,
            rule_matcher=rule_matcher,
            timeout_seconds=timeout_seconds,
            attempts=positive_int_env(
                "PROMETHEUS_ALERT_FETCH_ATTEMPTS",
                3,
                blank_as_missing=True,
            ),
            retry_delay_seconds=_nonnegative_float_setting(
                "PROMETHEUS_ALERT_RETRY_DELAY_SECONDS",
                2,
            ),
            sources=tuple(zip(query_urls, rules_urls, strict=True)),
        )


def scoped_alert_query(scope: AlertScope, *, extra_matchers: Sequence[str] = ()) -> str:
    """Build the scoped firing ``ALERTS`` selector that the bridge and digest share.

    The selector excludes the bridge CronJob's own alerts.

    Args:
        scope: Monitored namespaces, team, and bridge CronJob.
        extra_matchers: More PromQL label matchers, such as a severity filter.

    Returns:
        The PromQL ``ALERTS`` selector.
    """

    namespaces = scope.namespaces
    namespace_pattern = "|".join(re.escape(namespace) for namespace in namespaces)
    namespace_matcher = (
        f"namespace={json.dumps(namespaces[0])}"
        if len(namespaces) == 1
        else f"namespace=~{json.dumps(f'({namespace_pattern})')}"
    )
    matchers = (
        'alertstate="firing"',
        namespace_matcher,
        f"team={json.dumps(scope.team)}",
        'alertname=~"IHV.+"',
        f"cronjob!={json.dumps(scope.bridge_cronjob)}",
        *extra_matchers,
    )
    return "ALERTS{" + ",".join(matchers) + "}"


def _nonnegative_float_setting(name: str, default: float) -> float:
    """Return one nonnegative floating-point environment setting."""

    value = float(text_env(name, str(default)))
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return value


def request_json(
    url: str,
    parameters: Sequence[tuple[str, str]],
    *,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Read and validate one Prometheus JSON API response.

    Args:
        url: Prometheus API endpoint. It can already hold query parameters.
        parameters: Query parameters. ``partial_response=false`` is always added.
        timeout_seconds: Request timeout.

    Returns:
        The decoded response document.

    Raises:
        OSError: If the request fails.
        ValueError: If the answer is not a complete ``success`` document.
    """

    separator = "&" if "?" in url else "?"
    request = urllib.request.Request(
        f"{url}{separator}{urlencode([*parameters, ('partial_response', 'false')])}",
        headers={
            "Accept": "application/json",
            "User-Agent": "ihv-prometheus-email-bridge/2",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("status") != "success":
        detail = payload.get("error") if isinstance(payload, dict) else "invalid payload"
        raise ValueError(f"Prometheus API did not return success: {detail}")
    if payload.get("warnings"):
        raise ValueError("Prometheus API returned a partial response")
    return payload


def _query_firing_alerts(
    settings: PrometheusAlertQuerySettings,
) -> list[dict[str, Any]]:
    """Return alert-shaped records from the scoped ``ALERTS`` instant vector."""

    payload = request_json(
        settings.query_url,
        [
            ("query", settings.query),
            ("timeout", f"{settings.timeout_seconds:g}s"),
        ],
        timeout_seconds=settings.timeout_seconds,
    )
    data = payload.get("data")
    if not isinstance(data, dict) or data.get("resultType") != "vector":
        raise ValueError("Prometheus alert query did not return an instant vector")
    result = data.get("result")
    if not isinstance(result, list):
        raise ValueError("Prometheus alert query response did not contain a result list")

    alerts: list[dict[str, Any]] = []
    for sample in result:
        if not isinstance(sample, dict):
            continue
        metric = sample.get("metric")
        if not isinstance(metric, dict):
            continue
        labels = {
            key: value
            for key, value in metric.items()
            if isinstance(key, str)
            and isinstance(value, str)
            and key not in {"__name__", "alertstate"}
        }
        value = sample.get("value")
        sample_value = (
            value[1]
            if isinstance(value, list) and len(value) > 1 and isinstance(value[1], str)
            else ""
        )
        alerts.append(
            {
                "labels": labels,
                "annotations": {},
                "state": str(metric.get("alertstate", "firing")),
                "value": sample_value,
            }
        )
    return alerts


def _scoped_rules(
    settings: PrometheusAlertQuerySettings,
) -> list[dict[str, Any]]:
    """Return the matching IHV alerting rule definitions from one rules endpoint."""

    payload = request_json(
        settings.rules_url,
        [("type", "alert"), ("match[]", settings.rule_matcher)],
        timeout_seconds=settings.timeout_seconds,
    )
    data = payload.get("data")
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, list):
        raise ValueError("Prometheus scoped-rules response did not contain rule groups")
    rules: list[dict[str, Any]] = []
    for group in groups:
        group_rules = group.get("rules") if isinstance(group, dict) else None
        if isinstance(group_rules, list):
            rules.extend(rule for rule in group_rules if isinstance(rule, dict))
    return rules


def _scoped_rule_alerts(
    settings: PrometheusAlertQuerySettings,
) -> list[dict[str, Any]]:
    """Return active annotation-rich alerts from matching IHV rule definitions."""

    alerts: list[dict[str, Any]] = []
    for rule in _scoped_rules(settings):
        active = rule.get("alerts")
        if isinstance(active, list):
            alerts.extend(alert for alert in active if isinstance(alert, dict))
    return alerts


def _enrich_alerts(
    query_alerts: Sequence[dict[str, Any]],
    rule_alerts: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Prefer annotation-rich rule records for identities found by PromQL."""

    rule_records = {
        prometheus_alert_contract.alert_series_key(alert): alert
        for alert in rule_alerts
        if alert.get("state") == "firing"
    }
    return [
        rule_records.get(prometheus_alert_contract.alert_series_key(alert), alert)
        for alert in query_alerts
    ]


def _fetch_once(
    settings: PrometheusAlertQuerySettings,
) -> list[dict[str, Any]]:
    """Run one scoped alert query and enrich only its firing identities."""

    if settings.sources:
        available: dict[tuple[str, str], dict[str, Any]] = {}
        error: Exception | None = None
        with ThreadPoolExecutor(max_workers=len(settings.sources)) as pool:
            requests = [
                pool.submit(_fetch_once, source) for source in source_settings(settings)
            ]
            for request in requests:
                try:
                    result = request.result()
                except Exception as exc:
                    if error is None:
                        error = exc
                    continue
                available.update(
                    (prometheus_alert_contract.alert_series_key(alert), alert)
                    for alert in result
                )
        observed = list(available.values())
        if error is not None:
            raise PrometheusAlertQueryUnavailable(str(error), observed) from error
        return observed
    alerts = _query_firing_alerts(settings)
    if not alerts:
        return []
    try:
        rule_alerts = _scoped_rule_alerts(settings)
    except Exception as exc:
        print(
            "WARNING: scoped Prometheus rule enrichment failed; "
            f"using label-only alert reasons: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return alerts
    return _enrich_alerts(alerts, rule_alerts)


def source_settings(
    settings: PrometheusAlertQuerySettings,
) -> list[PrometheusAlertQuerySettings]:
    """Bind each replica's query and rule reads without crossing their backends.

    Args:
        settings: Settings that can name several replica sources.

    Returns:
        One settings object for each source. The list is empty when no sources are set.
    """

    return [
        replace(settings, query_url=query_url, rules_url=rules_url, sources=())
        for query_url, rules_url in settings.sources
    ]


def confirm_resolved_alerts(
    candidates: set[tuple[str, str]],
    *,
    scope: AlertScope,
) -> set[tuple[str, str]]:
    """Confirm missing query identities against the independent active-rule view.

    Args:
        candidates: Series identities that the scoped query no longer returns.
        scope: Monitored namespaces, team, and bridge CronJob.

    Returns:
        The candidates that no source reports as firing or pending.

    Raises:
        ValueError: If the scope names no namespace or a setting is invalid.
    """

    settings = PrometheusAlertQuerySettings.from_environment(scope)
    if settings.sources:
        with ThreadPoolExecutor(max_workers=len(settings.sources)) as pool:
            observations = list(pool.map(_scoped_rule_alerts, source_settings(settings)))
        alerts = [alert for group in observations for alert in group]
    else:
        alerts = _scoped_rule_alerts(settings)
    active = {
        prometheus_alert_contract.alert_series_key(alert)
        for alert in alerts
        if alert.get("state") in {"firing", "pending"}
    }
    return candidates - active


def fetch_firing_alerts(*, scope: AlertScope) -> list[dict[str, Any]]:
    """Fetch firing IHV alerts after bounded retry of the scoped PromQL query.

    Args:
        scope: Monitored namespaces, team, and bridge CronJob.

    Returns:
        The firing alerts, plus terminal Job failures that an earlier failed attempt saw.

    Raises:
        ValueError: If the scope names no namespace or a setting is invalid.
        PrometheusAlertQueryUnavailable: If every attempt fails. It carries the alerts that
            the failed attempts saw.
    """

    settings = PrometheusAlertQuerySettings.from_environment(scope)
    observed: dict[tuple[str, str], dict[str, Any]] = {}
    for attempt in range(1, settings.attempts + 1):
        try:
            complete = _fetch_once(settings)
        except Exception as exc:
            error = exc
            if isinstance(exc, PrometheusAlertQueryUnavailable):
                observed.update(
                    (prometheus_alert_contract.alert_series_key(a), a) for a in exc.alerts
                )
                if isinstance(exc.__cause__, Exception):
                    error = exc.__cause__
            if attempt >= settings.attempts:
                raise PrometheusAlertQueryUnavailable(
                    "scoped Prometheus alert query failed after "
                    f"{settings.attempts} attempts: {type(error).__name__}: {error}",
                    list(observed.values()),
                ) from error
            print(
                "WARNING: scoped Prometheus alert query attempt "
                f"{attempt}/{settings.attempts} failed: {type(error).__name__}: {error}",
                file=sys.stderr,
            )
            if settings.retry_delay_seconds:
                time.sleep(settings.retry_delay_seconds)
        else:
            if not observed:
                return complete
            identities = {
                prometheus_alert_contract.alert_series_key(alert) for alert in complete
            }
            return complete + [
                alert
                for identity, alert in observed.items()
                if identity not in identities
                and alert.get("labels", {}).get("alertname") == "IHVBatchJobFailed"
            ]
    raise AssertionError("unreachable Prometheus retry state")


def fetch_alert_rules(*, scope: AlertScope) -> list[dict[str, Any]]:
    """Return the scoped alerting rule definitions from every configured source.

    Args:
        scope: Monitored namespaces and team.

    Returns:
        The alerting rules of every source, in source order.
    """

    settings = PrometheusAlertQuerySettings.from_environment(scope)
    sources = source_settings(settings) or [settings]
    return [rule for source in sources for rule in _scoped_rules(source)]


__all__ = [
    "PrometheusAlertQuerySettings",
    "PrometheusAlertQueryUnavailable",
    "confirm_resolved_alerts",
    "fetch_alert_rules",
    "fetch_firing_alerts",
    "request_json",
    "scoped_alert_query",
    "source_settings",
]
