"""Replay GPU Pods that hold their allocation before any container starts."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_resource

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "k8s/monitoring/pod-resource-alerts.yaml"
SLOW, STALLED = "IHVGPUPodStartSlow", "IHVGPUPodStartStalled"
# The bridge sends critical alerts at once and puts warnings in the digest.
ROUTING = {
    SLOW: {"severity": "warning", "team": "ihv", "runbook": "ihv-monitoring"},
    STALLED: {"severity": "critical", "team": "ihv", "runbook": "ihv-monitoring"},
}
MINUTES = 31


def _rules() -> dict[str, dict[str, Any]]:
    resource = manifest_resource(MANIFEST, "PrometheusRule")
    return {
        rule["alert"]: rule
        for group in resource["spec"]["groups"]
        for rule in group["rules"]
        if "alert" in rule
    }


def _values(samples: list[str]) -> str:
    assert len(samples) == MINUTES
    return " ".join(samples)


def _flat(value: float, *, stop: int = MINUTES, gap: range = range(0)) -> str:
    """Return one sample a minute, absent in ``gap`` and stale from ``stop``."""
    samples = []
    for minute in range(MINUTES):
        if minute >= stop:
            samples.append("stale" if minute == stop else "_")
        elif minute in gap:
            samples.append("stale" if minute == gap.start else "_")
        else:
            samples.append(str(value))
    return _values(samples)


def _pod(
    pod: str,
    *,
    namespace: str = "ihv-cenic",
    gpu: bool = True,
    started_at: int | None = None,
    stop: int = MINUTES,
    gap: range = range(0),
) -> list[dict[str, str]]:
    """Return the kube-state-metrics series of a Pod scheduled at 60 seconds."""
    pod_labels = f'job="kube-state-metrics",namespace="{namespace}",pod="{pod}",uid="u-{pod}"'
    labels = pod_labels + ',container="main"'

    def changing(before: float, after: float) -> str:
        if started_at is None:
            return _flat(before, stop=stop, gap=gap)
        samples = _flat(before, stop=stop, gap=gap).split()
        for minute in range(started_at, min(stop, MINUTES)):
            if minute not in gap:
                samples[minute] = str(after)
        return _values(samples)

    series = [
        {
            "series": f"kube_pod_status_scheduled_time{{{pod_labels}}}",
            "values": _flat(60, stop=stop, gap=gap),
        },
        {
            "series": f'kube_pod_status_phase{{{pod_labels},phase="Pending"}}',
            "values": changing(1, 0),
        },
        {
            "series": f'kube_pod_status_phase{{{pod_labels},phase="Running"}}',
            "values": changing(0, 1),
        },
        {"series": f"kube_pod_container_status_running{{{labels}}}", "values": changing(0, 1)},
    ]
    resource = "nvidia_com_gpu" if gpu else "cpu"
    series.append(
        {
            "series": (
                f'kube_pod_container_resource_requests{{{labels},resource="{resource}",'
                'unit="integer"}'
            ),
            "values": _flat(1, stop=stop, gap=gap),
        }
    )
    return series


def _expected(alert: str, pod: str, waited: int) -> list[dict[str, Any]]:
    duration = f"{waited // 60}m {waited % 60}s"
    annotations = {
        key: value.replace("{{ $labels.namespace }}", "ihv-cenic")
        .replace("{{ $labels.pod }}", pod)
        .replace("{{ $value | humanizeDuration }}", duration)
        for key, value in _rules()[alert]["annotations"].items()
    }
    return [
        {
            "exp_labels": {**ROUTING[alert], "namespace": "ihv-cenic", "pod": pod},
            "exp_annotations": annotations,
        }
    ]


def _replay(tmp_path: Path, series: list[dict], tests: list[dict]) -> None:
    executable = shutil.which("promtool")
    assert executable, "promtool is required for GPU startup rule verification"
    resource = manifest_resource(MANIFEST, "PrometheusRule")
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": resource["spec"]["groups"]}))
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rule_file)],
                "evaluation_interval": "1m",
                "tests": [
                    {
                        "name": "gpu-startup",
                        "interval": "1m",
                        "input_series": series,
                        "alert_rule_test": tests,
                    }
                ],
            }
        )
    )
    result = subprocess.run(
        [executable, "test", "rules", str(replay)], text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _no_alerts_at(*minutes: int) -> list[dict[str, Any]]:
    return [
        {"eval_time": f"{minute}m", "alertname": alert, "exp_alerts": []}
        for minute in minutes
        for alert in (SLOW, STALLED)
    ]


def test_unstarted_gpu_pod_warns_at_300_and_pages_two_minutes_after_900(
    tmp_path: Path,
) -> None:
    """The clock starts at scheduling, so a pull or mount wait counts as GPU idle time."""
    tests = _no_alerts_at(5) + [
        {"eval_time": "6m", "alertname": SLOW, "exp_alerts": _expected(SLOW, "stuck", 300)},
        {"eval_time": "15m", "alertname": SLOW, "exp_alerts": _expected(SLOW, "stuck", 840)},
        {"eval_time": "15m", "alertname": STALLED, "exp_alerts": []},
        {"eval_time": "16m", "alertname": SLOW, "exp_alerts": []},
        {"eval_time": "17m", "alertname": STALLED, "exp_alerts": []},
        {
            "eval_time": "18m",
            "alertname": STALLED,
            "exp_alerts": _expected(STALLED, "stuck", 1020),
        },
    ]
    _replay(tmp_path, _pod("stuck"), tests)


@pytest.mark.parametrize(
    "case",
    ["started", "cpu_only", "other_namespace", "deleted"],
)
def test_other_pods_raise_no_startup_alert(tmp_path: Path, case: str) -> None:
    """Started, CPU-only, other-namespace, and deleted Pods raise no startup alert."""
    series = _pod("live", gpu=False)
    if case == "started":
        series += _pod("gpu", started_at=3)
    elif case == "cpu_only":
        series += _pod("gpu", gpu=False)
    elif case == "other_namespace":
        series += _pod("gpu", namespace="other-team")
    else:
        # The exporter still reports other Pods, so a missing Pod has been deleted.
        series += _pod("gpu", stop=4)
    _replay(tmp_path, series, _no_alerts_at(7, 16, 20))


def test_exporter_gap_keeps_the_last_observed_startup_state(tmp_path: Path) -> None:
    """A 10-minute exporter outage must not clear the alert or mark the Pod deleted."""
    gap = range(10, 20)
    series = _pod("stuck", gap=gap) + _pod("live", gpu=False, gap=gap)
    tests = [
        {
            "eval_time": "18m",
            "alertname": STALLED,
            "exp_alerts": _expected(STALLED, "stuck", 1020),
        },
        {
            "eval_time": "21m",
            "alertname": STALLED,
            "exp_alerts": _expected(STALLED, "stuck", 1200),
        },
    ]
    _replay(tmp_path, series, tests)


def test_rules_route_through_the_ihv_bridge() -> None:
    """Both alerts carry the team label. Only the hard limit pages, after two minutes."""
    rules = _rules()
    for alert, labels in ROUTING.items():
        assert rules[alert]["labels"] == labels
    assert "for" not in rules[SLOW]
    assert rules[STALLED]["for"] == "2m"


def test_rule_limits_match_the_worker_idle_policy() -> None:
    """The rule thresholds are the soft and hard limits of the worker clock."""
    from ingestion.workflows.splat_execution_budget import GpuIdleBudget

    budget = GpuIdleBudget(started_at=0)
    soft, hard = f"{budget.soft_seconds:g}", f"{budget.hard_seconds:g}"
    rules = _rules()
    assert (
        rules[SLOW]["expr"].strip() == f"(ihv:pod_gpu_start_wait:seconds >= {soft}) < {hard}"
    )
    assert rules[STALLED]["expr"].strip() == f"ihv:pod_gpu_start_wait:seconds >= {hard}"
