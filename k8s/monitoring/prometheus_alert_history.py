"""Read the history of scoped IHV alerts from every configured Prometheus source.

The warning digest uses this range read. It shares the settings, retry policy, and JSON
transport of :mod:`k8s.monitoring.prometheus_alert_query`, so one test fake serves both reads.
"""

from __future__ import annotations

import sys
import time

from k8s.monitoring import prometheus_alert_contract, prometheus_alert_query
from k8s.monitoring.prometheus_alert_scope import AlertScope


_TRANSPORT_LABELS = frozenset({"__name__", "alertstate", "prometheus", "prometheus_replica"})


def _range_series(
    settings: prometheus_alert_query.PrometheusAlertQuerySettings,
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
    payload = prometheus_alert_query.request_json(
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
    scope: AlertScope,
) -> list[tuple[dict[str, str], list[float]]]:
    """Read one range query from every configured source and join replica series.

    Each source gets the bounded retry policy. Every source must answer, so one missing
    replica cannot hide part of the history. Replica labels do not split one series.

    Args:
        query: PromQL range expression.
        start: Unix seconds of the first evaluation.
        end: Unix seconds of the last evaluation.
        step_seconds: Evaluation step.
        scope: Monitored namespaces and team that select the sources' settings.

    Returns:
        Each series' labels, without transport labels, and its sorted sample times.

    Raises:
        Exception: The last read error of a source that failed every attempt.
    """

    settings = prometheus_alert_query.PrometheusAlertQuerySettings.from_environment(scope)
    joined: dict[tuple[str, str], tuple[dict[str, str], set[float]]] = {}
    for source in prometheus_alert_query.source_settings(settings) or [settings]:
        for attempt in range(1, source.attempts + 1):
            try:
                rows = _range_series(
                    source, query, start=start, end=end, step_seconds=step_seconds
                )
                break
            except Exception as error:
                # The traceback of the last error does not name the source. Each line does.
                print(
                    f"WARNING: Prometheus range read attempt {attempt}/{source.attempts} "
                    f"of {source.query_url} failed: {type(error).__name__}: {error}",
                    file=sys.stderr,
                )
                if attempt >= source.attempts:
                    raise
                time.sleep(source.retry_delay_seconds)
        for labels, stamps in rows:
            identity = prometheus_alert_contract.alert_series_key({"labels": labels})
            joined.setdefault(identity, (labels, set()))[1].update(stamps)
    return [(labels, sorted(stamps)) for labels, stamps in joined.values()]


__all__ = ["fetch_alert_history"]
