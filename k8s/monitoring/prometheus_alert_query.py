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
    def from_environment(
        cls,
        *,
        namespaces: Sequence[str],
        team: str,
    ) -> PrometheusAlertQuerySettings:
        """Build validated settings for monitored namespaces and one team."""

        if not namespaces:
            raise ValueError("at least one Prometheus alert namespace is required")
        state_owner_name = text_env(
            "PROMETHEUS_ALERT_STATE_OWNER",
            "ihv-prometheus-alert-email",
        )

        query = os.environ.get("PROMETHEUS_ALERT_QUERY", "").strip() or scoped_alert_query(
            namespaces, team, excluded_cronjob=state_owner_name
        )
        # Generic cross-namespace rules inherit ``namespace`` from their result series, so
        # the rule definition itself has no static namespace label. Team ownership remains a
        # narrow rule-endpoint selector; the instant ALERTS query and contract enforce the
        # monitored namespace set before delivery.
        rule_matcher = f"{{team={json.dumps(team)}}}"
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


def scoped_alert_query(
    namespaces: Sequence[str],
    team: str,
    *,
    excluded_cronjob: str,
    extra_matchers: Sequence[str] = (),
) -> str:
    """Build the scoped firing ``ALERTS`` selector that the bridge and digest share.

    Args:
        namespaces: Allowed alert namespace labels.
        team: Required alert team label.
        excluded_cronjob: CronJob whose own alerts stay out of delivery.
        extra_matchers: More PromQL label matchers, such as a severity filter.

    Returns:
        The PromQL ``ALERTS`` selector.
    """

    namespace_pattern = "|".join(re.escape(namespace) for namespace in namespaces)
    namespace_matcher = (
        f"namespace={json.dumps(namespaces[0])}"
        if len(namespaces) == 1
        else f"namespace=~{json.dumps(f'({namespace_pattern})')}"
    )
    matchers = (
        'alertstate="firing"',
        namespace_matcher,
        f"team={json.dumps(team)}",
        'alertname=~"IHV.+"',
        f"cronjob!={json.dumps(excluded_cronjob)}",
        *extra_matchers,
    )
    return "ALERTS{" + ",".join(matchers) + "}"


def _nonnegative_float_setting(name: str, default: float) -> float:
    """Return one nonnegative floating-point environment setting."""

    value = float(text_env(name, str(default)))
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return value


def _request_json(
    url: str,
    parameters: Sequence[tuple[str, str]],
    *,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Read and validate one Prometheus JSON API response."""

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

    payload = _request_json(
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

    payload = _request_json(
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
                pool.submit(_fetch_once, source) for source in _source_settings(settings)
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


def _source_settings(
    settings: PrometheusAlertQuerySettings,
) -> list[PrometheusAlertQuerySettings]:
    """Bind each replica's query and rule reads without crossing their backends."""
    return [
        replace(settings, query_url=query_url, rules_url=rules_url, sources=())
        for query_url, rules_url in settings.sources
    ]


def confirm_resolved_alerts(
    candidates: set[tuple[str, str]],
    *,
    namespaces: Sequence[str],
    team: str,
) -> set[tuple[str, str]]:
    """Confirm missing query identities against the independent active-rule view."""

    settings = PrometheusAlertQuerySettings.from_environment(namespaces=namespaces, team=team)
    if settings.sources:
        with ThreadPoolExecutor(max_workers=len(settings.sources)) as pool:
            observations = list(pool.map(_scoped_rule_alerts, _source_settings(settings)))
        alerts = [alert for group in observations for alert in group]
    else:
        alerts = _scoped_rule_alerts(settings)
    active = {
        prometheus_alert_contract.alert_series_key(alert)
        for alert in alerts
        if alert.get("state") in {"firing", "pending"}
    }
    return candidates - active


def fetch_firing_alerts(
    *,
    namespaces: Sequence[str],
    team: str,
) -> list[dict[str, Any]]:
    """Fetch firing IHV alerts after bounded retry of the scoped PromQL query."""

    settings = PrometheusAlertQuerySettings.from_environment(
        namespaces=namespaces,
        team=team,
    )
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


_TRANSPORT_LABELS = frozenset({"__name__", "alertstate", "prometheus", "prometheus_replica"})


def _range_series(
    settings: PrometheusAlertQuerySettings,
    query: str,
    *,
    start: int,
    end: int,
    step_seconds: int,
) -> list[tuple[dict[str, str], list[float]]]:
    """Return labels and sample times for each series of one ``query_range`` read."""

    base, separator, parameters = settings.query_url.partition("?")
    if not base.endswith("/query"):
        raise ValueError("A Prometheus query URL must end in /query to derive its range URL")
    payload = _request_json(
        f"{base}_range{separator}{parameters}",
        [
            ("query", query),
            ("start", str(start)),
            ("end", str(end)),
            ("step", str(step_seconds)),
            ("timeout", f"{settings.timeout_seconds:g}s"),
        ],
        timeout_seconds=settings.timeout_seconds,
    )
    data = payload.get("data")
    if not isinstance(data, dict) or data.get("resultType") != "matrix":
        raise ValueError("Prometheus range query did not return a matrix")
    result = data.get("result")
    if not isinstance(result, list):
        raise ValueError("Prometheus range query response did not contain a result list")
    series: list[tuple[dict[str, str], list[float]]] = []
    for sample in result:
        metric = sample.get("metric") if isinstance(sample, dict) else None
        values = sample.get("values") if isinstance(sample, dict) else None
        if not isinstance(metric, dict) or not isinstance(values, list):
            continue
        labels = {
            key: value
            for key, value in metric.items()
            if isinstance(key, str) and isinstance(value, str) and key not in _TRANSPORT_LABELS
        }
        stamps = [float(point[0]) for point in values if isinstance(point, list) and point]
        series.append((labels, stamps))
    return series


def fetch_alert_history(
    query: str,
    *,
    start: int,
    end: int,
    step_seconds: int,
    namespaces: Sequence[str],
    team: str,
) -> list[tuple[dict[str, str], list[float]]]:
    """Read one range query from every configured source and join replica series.

    Each source gets the bounded retry policy. Every source must answer, so one missing
    replica cannot hide part of the history. Replica labels do not split one series.

    Args:
        query: PromQL range expression.
        start: Unix seconds of the first evaluation.
        end: Unix seconds of the last evaluation.
        step_seconds: Evaluation step.
        namespaces: Allowed alert namespace labels.
        team: Required alert team label.

    Returns:
        Each series' labels, without transport labels, and its sorted sample times.

    Raises:
        Exception: The last read error of a source that failed every attempt.
    """

    settings = PrometheusAlertQuerySettings.from_environment(namespaces=namespaces, team=team)
    joined: dict[tuple[str, str], tuple[dict[str, str], set[float]]] = {}
    for source in _source_settings(settings) or [settings]:
        for attempt in range(1, source.attempts + 1):
            try:
                rows = _range_series(
                    source, query, start=start, end=end, step_seconds=step_seconds
                )
                break
            except Exception as error:
                if attempt >= source.attempts:
                    raise
                print(
                    f"WARNING: Prometheus range read attempt {attempt}/{source.attempts} "
                    f"failed: {type(error).__name__}: {error}",
                    file=sys.stderr,
                )
                time.sleep(source.retry_delay_seconds)
        for labels, stamps in rows:
            identity = prometheus_alert_contract.alert_series_key({"labels": labels})
            joined.setdefault(identity, (labels, set()))[1].update(stamps)
    return [(labels, sorted(stamps)) for labels, stamps in joined.values()]


def fetch_alert_rules(*, namespaces: Sequence[str], team: str) -> list[dict[str, Any]]:
    """Return the scoped alerting rule definitions from every configured source.

    Args:
        namespaces: Allowed alert namespace labels.
        team: Required alert team label.

    Returns:
        The alerting rules of every source, in source order.
    """

    settings = PrometheusAlertQuerySettings.from_environment(namespaces=namespaces, team=team)
    sources = _source_settings(settings) or [settings]
    return [rule for source in sources for rule in _scoped_rules(source)]


__all__ = [
    "PrometheusAlertQuerySettings",
    "PrometheusAlertQueryUnavailable",
    "confirm_resolved_alerts",
    "fetch_alert_history",
    "fetch_alert_rules",
    "fetch_firing_alerts",
    "scoped_alert_query",
]
