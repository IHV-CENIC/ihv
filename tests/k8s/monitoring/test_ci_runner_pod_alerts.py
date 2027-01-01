"""Replay a GitLab runner job Pod that the runner did not delete."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import yaml

from tests.support.k8s_manifest_support import manifest_resource

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "k8s/monitoring/pod-resource-alerts.yaml"
ALERT = "IHVCIRunnerPodLeftover"
POD = "runner-qbbmo3vsr-project-6066-concurrent-1-glqyxijf"


def test_finished_runner_pod_alerts_after_30_minutes(tmp_path: Path) -> None:
    """Alert on a finished runner Pod after 30 minutes, and on no other Pod."""

    resource = manifest_resource(MANIFEST, "PrometheusRule")
    rule = next(
        rule
        for group in resource["spec"]["groups"]
        for rule in group["rules"]
        if rule.get("alert") == ALERT
    )
    assert rule["labels"]["severity"] == "warning"
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": [{"name": "ci", "rules": [rule]}]}))

    def completed(pod: str, values: str) -> dict[str, str]:
        """Give a Pod that completed at time 0."""
        return {
            "series": f'kube_pod_completion_time{{namespace="ihv-cenic",pod="{pod}"}}',
            "values": values,
        }

    labels = {**rule["labels"], "namespace": "ihv-cenic", "pod": POD}
    annotations = {
        key: value.replace("{{ $labels.namespace }}", "ihv-cenic").replace(
            "{{ $labels.pod }}", POD
        )
        for key, value in rule["annotations"].items()
    }
    firing = [{"exp_labels": labels, "exp_annotations": annotations}]
    tests = [
        {
            "name": "a leftover runner Pod",
            "interval": "1m",
            "input_series": [
                completed(POD, "0+0x60"),
                completed("map-dagster-run-abc", "0+0x60"),
            ],
            "alert_rule_test": [
                {"eval_time": "29m", "alertname": ALERT, "exp_alerts": []},
                {"eval_time": "31m", "alertname": ALERT, "exp_alerts": firing},
            ],
        },
        {
            # We delete the Pod at 40m, and kube-state-metrics stops reporting it.
            "name": "the deleted Pod",
            "interval": "1m",
            "input_series": [completed(POD, "0+0x40 stale")],
            "alert_rule_test": [{"eval_time": "50m", "alertname": ALERT, "exp_alerts": []}],
        },
    ]
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rules)], "evaluation_interval": "1m", "tests": tests}
        )
    )
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for the CI runner alert replay"
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stdout + result.stderr
