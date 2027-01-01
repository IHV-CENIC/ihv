"""Replay Deployment and StatefulSet availability through the IHV workload rules."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_resource

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "k8s/monitoring/workload-availability-alerts.yaml"
# The bridge selects IHV alerts by team and sends critical alerts at once.
ROUTING = {"severity": "critical", "team": "ihv", "runbook": "ihv-monitoring"}
KIND = {
    "IHVDeploymentUnavailable": (
        "deployment",
        "kube_deployment_spec_replicas",
        "kube_deployment_status_replicas_available",
    ),
    "IHVStatefulSetUnavailable": (
        "statefulset",
        "kube_statefulset_replicas",
        "kube_statefulset_status_replicas_ready",
    ),
}


def _rules() -> dict[str, dict[str, Any]]:
    resource = manifest_resource(MANIFEST, "PrometheusRule")
    return {
        rule["alert"]: rule
        for group in resource["spec"]["groups"]
        for rule in group["rules"]
        if "alert" in rule
    }


def _series(alert: str, namespace: str, name: str, desired: str, ready: str) -> list[dict]:
    """Return the desired and ready series of one workload as kube-state-metrics labels it."""
    label, desired_metric, ready_metric = KIND[alert]
    labels = (
        f'job="kube-state-metrics",instance="10.0.0.1:8080",namespace="{namespace}",'
        f'{label}="{name}"'
    )
    return [
        {"series": f"{desired_metric}{{{labels}}}", "values": desired},
        {"series": f"{ready_metric}{{{labels}}}", "values": ready},
    ]


def _expected(alert: str, namespace: str, name: str) -> list[dict[str, Any]]:
    label = KIND[alert][0]
    annotations = {
        key: value.replace("{{ $labels.namespace }}", namespace).replace(
            "{{ $labels." + label + " }}", name
        )
        for key, value in _rules()[alert]["annotations"].items()
    }
    return [
        {
            "exp_labels": {**ROUTING, "namespace": namespace, label: name},
            "exp_annotations": annotations,
        }
    ]


def _replay(tmp_path: Path, alert: str, series: list[dict], tests: list[dict]) -> None:
    executable = shutil.which("promtool")
    assert executable, "promtool is required for workload availability rule verification"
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
                        "name": alert,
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


def _gapped(value: int) -> str:
    """Return 61 one-minute samples with two scrape gaps, like the flapping exporter."""
    samples = []
    for minute in range(61):
        gap = 10 <= minute < 28 or 33 <= minute < 45
        first = minute in (10, 33)
        samples.append("stale" if gap and first else "_" if gap else str(value))
    return " ".join(samples)


@pytest.mark.parametrize("alert", sorted(KIND))
def test_scrape_gaps_do_not_reset_the_pending_alert(tmp_path: Path, alert: str) -> None:
    """kube-state-metrics gaps of up to 18 minutes keep the last observed availability."""
    name = "gapped-workload"
    tests = [
        {"eval_time": "29m", "alertname": alert, "exp_alerts": []},
        {
            "eval_time": "31m",
            "alertname": alert,
            "exp_alerts": _expected(alert, "ihv-cenic", name),
        },
    ]
    series = _series(alert, "ihv-cenic", name, _gapped(1), _gapped(0))
    _replay(tmp_path, alert, series, tests)


@pytest.mark.parametrize("alert", sorted(KIND))
@pytest.mark.parametrize(
    ("case", "namespace", "desired", "ready", "firing"),
    [
        # The splat-review viewer: one replica, none ready for more than 30 minutes.
        ("down", "ihv-cenic", "1+0x60", "0+0x60", {"29m": False, "31m": True}),
        # The CoAP transport: one of two replicas ready.
        ("partial", "nrp-thingsboard", "2+0x60", "1+0x60", {"29m": False, "31m": True}),
        # A rollout or restart that recovers inside 30 minutes.
        ("recovers", "ihv-cenic", "1+0x60", "0+0x20 1+0x40", {"31m": False, "50m": False}),
        # A workload scaled to zero on purpose.
        ("scaled_to_zero", "ihv-cenic", "0+0x60", "0+0x60", {"31m": False}),
        ("healthy", "ihv-cenic", "3+0x60", "3+0x60", {"31m": False}),
        # Other tenants are outside the IHV scope.
        ("other_namespace", "other-team", "1+0x60", "0+0x60", {"31m": False}),
    ],
)
def test_unavailable_workload_alerts_after_30_minutes(
    tmp_path: Path,
    alert: str,
    case: str,
    namespace: str,
    desired: str,
    ready: str,
    firing: dict[str, bool],
) -> None:
    """Fire critical alerts for IHV workloads below their replica count for 30 minutes."""
    name = f"{case.replace('_', '-')}-workload"
    tests = [
        {
            "eval_time": at,
            "alertname": alert,
            "exp_alerts": _expected(alert, namespace, name) if fires else [],
        }
        for at, fires in firing.items()
    ]
    _replay(tmp_path, alert, _series(alert, namespace, name, desired, ready), tests)


def test_rules_are_namespace_owned_and_routed_to_the_bridge() -> None:
    """Keep the rule in the alert namespace with the labels that the bridge selects."""
    resource = manifest_resource(MANIFEST, "PrometheusRule")
    assert resource["metadata"]["namespace"] == "nrp-thingsboard"
    assert resource["metadata"]["labels"]["prometheus"] == "k8s"
    rules = _rules()
    assert set(rules) == set(KIND) | {"IHVPodImagePullStalled"}
    for rule in (rules[name] for name in KIND):
        assert rule["for"] == "30m"
        assert {key: rule["labels"][key] for key in ROUTING} == ROUTING


def test_reconciler_checks_applies_and_reads_back_the_rule() -> None:
    """The alert reconciler owns this rule like the other IHV rule manifests."""
    reconciler = (ROOT / "k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh").read_text()
    assert (
        'AVAILABILITY_MONITOR_MANIFEST="${SCRIPT_DIR}/workload-availability-alerts.yaml"'
        in (reconciler)
    )
    assert 'kubectl apply --dry-run=server -f "${AVAILABILITY_MONITOR_MANIFEST}"' in reconciler
    assert 'kubectl apply -f "${AVAILABILITY_MONITOR_MANIFEST}"' in reconciler
    assert "prometheusrule/ihv-workload-availability" in reconciler
