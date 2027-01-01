"""Replay the waits for an image through ``IHVPodImagePullStalled``."""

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
ALERT = "IHVPodImagePullStalled"
# A warning goes to the digest, not to an email at once.
ROUTING = {"severity": "warning", "team": "ihv", "runbook": "ihv-monitoring"}


def _rule() -> dict[str, Any]:
    resource = manifest_resource(MANIFEST, "PrometheusRule")
    return next(
        rule
        for group in resource["spec"]["groups"]
        for rule in group["rules"]
        if rule.get("alert") == ALERT
    )


def _waiting(namespace: str, reason: str, values: str) -> dict[str, str]:
    labels = (
        f'job="kube-state-metrics",instance="10.0.0.1:8080",namespace="{namespace}",'
        f'pod="stuck-0",uid="u1",container="main",reason="{reason}"'
    )
    return {
        "series": f"kube_pod_container_status_waiting_reason{{{labels}}}",
        "values": values,
    }


def _expected(namespace: str) -> list[dict[str, Any]]:
    labels = {"namespace": namespace, "pod": "stuck-0", "container": "main"}
    annotations = {}
    for key, value in _rule()["annotations"].items():
        for label, text in labels.items():
            value = value.replace("{{ $labels." + label + " }}", text)
        annotations[key] = value
    return [{"exp_labels": {**ROUTING, **labels}, "exp_annotations": annotations}]


def _replay(tmp_path: Path, series: list[dict[str, str]], tests: list[dict[str, Any]]) -> None:
    executable = shutil.which("promtool")
    assert executable, "promtool is required for image pull rule verification"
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
                        "name": ALERT,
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


def _alternating(reason_first: bool, minutes: int) -> str:
    """Return one sample each minute of a reason that holds every other minute."""
    return " ".join(
        "1" if (minute % 2 == 0) == reason_first else "_" for minute in range(minutes)
    )


@pytest.mark.parametrize(
    ("case", "namespace", "series", "firing"),
    [
        # A database Pod that the recovery only reports waits until the node pulls.
        (
            "reported",
            "nrp-thingsboard",
            [("ImagePullBackOff", "1+0x60")],
            {"9m": False, "16m": True},
        ),
        # The kubelet moves between the two reasons within one wait.
        (
            "alternating",
            "ihv-cenic",
            [
                ("ErrImagePull", _alternating(True, 60)),
                ("ImagePullBackOff", _alternating(False, 60)),
            ],
            {"9m": False, "16m": True},
        ),
        # The recovery replaced the Pod after 6 minutes, so its series ended.
        (
            "replaced",
            "ihv-cenic",
            [("ImagePullBackOff", "1+0x6")],
            {"10m": False, "15m": False},
        ),
        # A slow pull that still moves shows ContainerCreating, which the budget signal covers.
        ("pulling", "ihv-cenic", [("ContainerCreating", "1+0x60")], {"30m": False}),
        # Other tenants are outside the IHV scope.
        ("other", "other-team", [("ImagePullBackOff", "1+0x60")], {"30m": False}),
    ],
)
def test_a_pod_alerts_after_it_fails_to_pull_for_10_to_15_minutes(
    tmp_path: Path,
    case: str,
    namespace: str,
    series: list[tuple[str, str]],
    firing: dict[str, bool],
) -> None:
    """Fire for a wait that the recovery did not end, and stay quiet for one that it did."""
    tests = [
        {
            "eval_time": at,
            "alertname": ALERT,
            "exp_alerts": _expected(namespace) if fires else [],
        }
        for at, fires in firing.items()
    ]
    _replay(
        tmp_path, [_waiting(namespace, reason, values) for reason, values in series], tests
    )
