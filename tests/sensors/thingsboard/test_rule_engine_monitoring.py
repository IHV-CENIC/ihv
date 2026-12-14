"""Verify the ThingsBoard rule-engine metrics, their scrape, and the failed-message alerts."""

from functools import cache
from pathlib import Path
import re
from typing import Any

import pytest

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource
from tests.support.prometheus_alert_test_support import promtool_series, replay_alert_rule

ROOT = Path(__file__).parents[3]
NATIVE = ROOT / "sensors/thingsboard/k8s/native"
APPLICATION = NATIVE / "04-application.yaml"
MONITORING = NATIVE / "rule-engine-monitoring.yaml"
JOB = "thingsboard-native-rule-engine-metrics"
ALERT_LABELS = {
    "namespace": "nrp-thingsboard",
    "team": "ihv",
    "severity": "critical",
    "runbook": "ihv-monitoring",
}


def _environment(deployment: str) -> dict[str, str]:
    """Return the literal environment values of one container Deployment."""

    resource = manifest_resource(manifest_documents(APPLICATION), "Deployment", deployment)
    (container,) = resource["spec"]["template"]["spec"]["containers"]
    return {item["name"]: item["value"] for item in container["env"] if "value" in item}


def _rule(alert: str) -> dict[str, Any]:
    """Return one alert rule from the rule-engine PrometheusRule."""

    resource = manifest_resource(
        manifest_documents(MONITORING), "PrometheusRule", "ihv-thingsboard-rule-engine"
    )
    (rule,) = [
        rule
        for group in resource["spec"]["groups"]
        for rule in group["rules"]
        if rule["alert"] == alert
    ]
    return rule


def _alert(series: dict[str, str], summary: str, description: str) -> dict[str, Any]:
    """Return one expected critical alert with its series labels and its email text."""

    return {
        "exp_labels": {**ALERT_LABELS, **series},
        "exp_annotations": {"summary": summary, "description": description},
    }


@cache
def _metric_relabelings() -> tuple[dict[str, Any], ...]:
    """Return the metric relabel steps of the rule-engine ServiceMonitor endpoint."""

    monitor = manifest_resource(
        manifest_documents(MONITORING), "ServiceMonitor", "ihv-thingsboard-rule-engine"
    )
    (endpoint,) = monitor["spec"]["endpoints"]
    return tuple(endpoint["metricRelabelings"])


def _scrape(metric: str, labels: dict[str, str]) -> dict[str, str] | None:
    """Apply the ServiceMonitor metric relabelings to one exported series, as Prometheus does.

    Returns:
        The stored labels with ``__name__``, or ``None`` when the scrape drops the series.

    Raises:
        ValueError: A relabel step uses an action that this emulation does not apply.
    """

    stored = {"__name__": metric, **labels}
    for step in _metric_relabelings():
        source = ";".join(stored.get(label, "") for label in step["sourceLabels"])
        match = re.fullmatch(step["regex"], source)
        if step["action"] == "keep":
            if match is None:
                return None
        elif step["action"] == "replace":
            if match is not None:
                replacement = step["replacement"].replace("$", "\\")
                stored[step["targetLabel"]] = match.expand(replacement)
        else:
            raise ValueError(f"unsupported relabel action: {step['action']}")
    return stored


def _counter(metric: str, pod: str, stat: str, values: str) -> dict[str, str]:
    """Return one exported rule-engine counter, as the scrape stores it, as promtool input."""

    stored = _scrape(metric, {"namespace": "nrp-thingsboard", "pod": pod, "statsName": stat})
    assert stored is not None, metric
    return {"series": promtool_series(stored.pop("__name__"), stored), "values": values}


def test_rule_engine_exports_prometheus_metrics_and_core_does_not():
    """Only the rule engine turns on the actuator Prometheus endpoint on its HTTP port."""

    rule_engine = _environment("thingsboard-native-rule-engine")
    assert rule_engine["METRICS_ENABLED"] == "true"
    assert rule_engine["METRICS_ENDPOINTS_EXPOSE"] == "prometheus"
    assert "METRICS_ENABLED" not in _environment("thingsboard-native-core")


def test_scrape_reaches_each_rule_engine_pod_and_keeps_only_queue_and_script_counters():
    """The Service selects the rule-engine Pods, and the shared Prometheus keeps 3 families.

    The scrape names the queue or the script engine of each kept counter in a label.
    """

    documents = manifest_documents(MONITORING)
    service = manifest_resource(documents, "Service", JOB)
    monitor = manifest_resource(documents, "ServiceMonitor", "ihv-thingsboard-rule-engine")
    deployment = manifest_resource(
        manifest_documents(APPLICATION), "Deployment", "thingsboard-native-rule-engine"
    )
    template = deployment["spec"]["template"]
    assert service["spec"]["clusterIP"] == "None"
    assert service["spec"]["selector"].items() <= template["metadata"]["labels"].items()
    (port,) = service["spec"]["ports"]
    (container,) = template["spec"]["containers"]
    assert port["targetPort"] == container["readinessProbe"]["tcpSocket"]["port"] == 8080
    selector = monitor["spec"]["selector"]["matchLabels"]
    assert selector.items() <= service["metadata"]["labels"].items()
    (endpoint,) = monitor["spec"]["endpoints"]
    assert (endpoint["port"], endpoint["path"]) == (port["name"], "/actuator/prometheus")
    kept = {
        "ruleEngine_Main_total": {"queue": "Main"},
        "ruleEngine_HighPriority_total": {"queue": "HighPriority"},
        "ruleEngine_SequentialByOriginator_total": {"queue": "SequentialByOriginator"},
        "jsInvoke_total": {"engine": "js"},
        "tbelInvoke_total": {"engine": "tbel"},
    }
    for metric, added in kept.items():
        assert _scrape(metric, {"statsName": "totalMsgs"}) == {
            "__name__": metric,
            "statsName": "totalMsgs",
            **added,
        }
    # The last two names contain a kept name, so they show that the keep regex is anchored.
    dropped = (
        "jvm_memory_used_bytes",
        "housekeeper_total",
        "ruleEngine_Main_total_created",
        "nodejsInvoke_total",
    )
    for metric in dropped:
        assert _scrape(metric, {}) is None, metric


@pytest.mark.parametrize(
    ("queue", "stat", "values", "eval_time", "failed"),
    [
        # A slow database write times out about 1 message a minute while a backlog drains.
        pytest.param("Main", "timeoutMsgs", "0+1x30", "28m", None, id="slow-writes"),
        # Partitions move to the other Pods when one Pod starts or stops. The burst stays
        # pending, and it leaves the 5-minute window before the 10 minutes of the for end.
        pytest.param("Main", "timeoutMsgs", "0 0 0 50 50x30", "6m", None, id="burst-pending"),
        pytest.param("Main", "timeoutMsgs", "0 0 0 50 50x30", "14m", None, id="burst-gone"),
        # December 12: a faulty Pod timed out about 35 messages each minute.
        pytest.param("Main", "timeoutMsgs", "0+35x30", "28m", "175", id="sustained-timeouts"),
        pytest.param("Main", "failedMsgs", "0+3x30", "28m", "15", id="sustained-failures"),
        # HighPriority retries without limit, so a fault there counts only retried attempts.
        pytest.param("HighPriority", "tmpTimeout", "0+3x30", "28m", "15", id="retried"),
    ],
)
def test_failing_alert_names_the_faulty_pod_and_queue(
    tmp_path: Path, queue: str, stat: str, values: str, eval_time: str, failed: str | None
) -> None:
    """Alert on the Pod queue that keeps failing messages, and not on a burst or slow writes.

    Each Pod exports the same statistics for all three queues, as ThingsBoard does.
    """

    inputs = [
        _counter(f"ruleEngine_{each_queue}_total", pod, statistic, "0x30")
        for each_queue in ("Main", "HighPriority", "SequentialByOriginator")
        for pod in ("re-faulty", "re-healthy")
        for statistic in ("failedMsgs", "timeoutMsgs", "tmpFailed", "tmpTimeout")
        if (each_queue, pod, statistic) != (queue, "re-faulty", stat)
    ]
    inputs += [
        _counter(f"ruleEngine_{queue}_total", "re-faulty", stat, values),
        _counter("ruleEngine_Main_total", "re-healthy", "successfulMsgs", "0+50x30"),
    ]
    replay_alert_rule(
        tmp_path,
        _rule("IHVThingsBoardRuleEngineFailing"),
        inputs,
        []
        if failed is None
        else [
            _alert(
                {"pod": "re-faulty", "queue": queue},
                f"ThingsBoard rule-engine Pod re-faulty fails {queue} messages",
                f"Rule-engine Pod re-faulty failed or timed out {failed} messages of the "
                f"{queue} queue in 5 minutes. Their telemetry can be missing. Check its log "
                'for RECEIVED INVALID MESSAGE and "Timeout to process". On December 12 a '
                "restart of the Pod stopped the fault.",
            )
        ],
        eval_time,
    )


def test_script_failure_alert_counts_javascript_and_tbel(tmp_path: Path) -> None:
    """Failed and timed-out script calls of both engines add up to one Pod alert."""

    inputs = [
        _counter(f"{engine}Invoke_total", pod, stat, "0+2x30" if pod == "re-a" else "0x30")
        for engine in ("js", "tbel")
        for pod in ("re-a", "re-b")
        for stat in ("failures", "timeouts")
    ]
    inputs.append(_counter("tbelInvoke_total", "re-b", "requests", "0+100x30"))
    replay_alert_rule(
        tmp_path,
        _rule("IHVThingsBoardRuleScriptFailing"),
        inputs,
        [
            _alert(
                {"pod": "re-a"},
                "ThingsBoard rule scripts fail on rule-engine Pod re-a",
                "Rule-engine Pod re-a counted 40 failed or timed-out JavaScript and TBEL "
                "calls in 5 minutes. A failed script sends its message to the Failure "
                "branch, which can skip storage. Check the rule-engine and "
                "thingsboard-native-js logs.",
            )
        ],
        "28m",
    )


@pytest.mark.parametrize(
    ("targets", "missing"),
    [
        pytest.param({}, True, id="no-targets"),
        pytest.param({"re-a": "1x20", "re-b": "0x20"}, True, id="one-pod-down"),
        pytest.param({"re-a": "1x20", "re-b": "1x20"}, False, id="all-up"),
    ],
)
def test_metrics_missing_alert_fires_without_every_scrape(
    tmp_path: Path, targets: dict[str, str], missing: bool
) -> None:
    """Alert when no rule-engine target exists or when one target fails its scrape."""

    inputs = [
        {
            "series": promtool_series(
                "up", {"namespace": "nrp-thingsboard", "job": JOB, "pod": pod}
            ),
            "values": values,
        }
        for pod, values in targets.items()
    ]
    replay_alert_rule(
        tmp_path,
        _rule("IHVThingsBoardRuleEngineMetricsMissing"),
        inputs,
        [
            _alert(
                {},
                "ThingsBoard rule-engine metrics are missing",
                "Prometheus cannot scrape at least one rule-engine Pod at "
                "/actuator/prometheus. Check METRICS_ENABLED on the "
                "thingsboard-native-rule-engine Deployment, the "
                "thingsboard-native-rule-engine-metrics Service, and the "
                "ihv-thingsboard-rule-engine ServiceMonitor.",
            )
        ]
        if missing
        else [],
        "15m",
    )


@pytest.mark.parametrize(
    ("stalled", "eval_time", "fires"),
    [
        # The Pod stops after 10 minutes. Its 15-minute window is empty from minute 25, and
        # the 10 minutes of the for end at minute 35.
        pytest.param("0+50x10 500x50", "30m", False, id="stall-pending"),
        pytest.param("0+50x10 500x50", "36m", True, id="stalled"),
        # A Pod with little traffic still makes progress.
        pytest.param("0+1x60", "40m", False, id="slow"),
    ],
)
def test_stalled_alert_names_a_pod_that_stops_processing_main_messages(
    tmp_path: Path, stalled: str, eval_time: str, fires: bool
) -> None:
    """Alert on a Pod whose Main queue makes no progress while another Pod still processes.

    Such a Pod adds no failed or timed-out count. On December 14 each Pod processed at least
    64 Main messages in every 10 minutes.
    """

    inputs = [
        _counter("ruleEngine_Main_total", "re-stalled", "totalMsgs", stalled),
        _counter("ruleEngine_Main_total", "re-healthy", "totalMsgs", "0+50x60"),
    ]
    replay_alert_rule(
        tmp_path,
        _rule("IHVThingsBoardRuleEngineStalled"),
        inputs,
        [
            _alert(
                {"pod": "re-stalled"},
                "ThingsBoard rule-engine Pod re-stalled processes no Main messages",
                "Rule-engine Pod re-stalled processed no message of the Main queue in 15 "
                "minutes, while the other rule-engine Pods processed messages. The devices of "
                "its partitions get no new ThingsBoard telemetry, and no failed or timed-out "
                "count shows it. Check its log, and restart the Pod if its consumer does not "
                "recover.",
            )
        ]
        if fires
        else [],
        eval_time,
    )


def test_stalled_alert_stays_quiet_when_no_pod_processes_messages(tmp_path: Path) -> None:
    """Leave a stop of all input to the ThingsBoard freshness alert, which names its cause."""

    inputs = [
        _counter("ruleEngine_Main_total", pod, "totalMsgs", "100x60")
        for pod in ("re-a", "re-b")
    ]
    replay_alert_rule(tmp_path, _rule("IHVThingsBoardRuleEngineStalled"), inputs, [], "40m")
