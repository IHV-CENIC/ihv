"""Replay the proposed terminal-Pod exclusion without changing shared monitoring."""

from pathlib import Path
import shutil
import subprocess

import pytest
import yaml


ROOT = Path(__file__).parents[2]
RULES = ROOT / "k8s/monitoring/patches/kube-container-waiting.rules.yaml"


def test_waiting_rule_with_prometheus(tmp_path: Path) -> None:
    """Keep active, unknown, and unrelated Pods visible while excluding terminal UIDs."""
    promtool = shutil.which("promtool")
    if promtool is None:
        pytest.skip("promtool is required for waiting alert replay")

    cases = []

    def case(
        name: str,
        *,
        namespace: str = "ihv-cenic",
        phase: str | None = "Running",
        phase_values: str = "1+0x70",
        phase_uid: str = "current",
        phase_cluster: str = "nautilus",
        reason: str = "ImagePullBackOff",
        waiting_values: str = "1+0x70",
        checks: tuple[tuple[str, int], ...] = (("61m", 1),),
    ) -> None:
        labels = (
            f'job="kube-state-metrics",cluster="nautilus",namespace="{namespace}",'
            f'pod="workload",uid="current"'
        )
        series = [
            {
                "series": (
                    f"kube_pod_container_status_waiting_reason{{{labels},"
                    f'container="main",reason="{reason}"}}'
                ),
                "values": waiting_values,
            }
        ]
        if phase is not None:
            series.append(
                {
                    "series": (
                        'kube_pod_status_phase{job="kube-state-metrics",'
                        f'cluster="{phase_cluster}",namespace="{namespace}",'
                        f'pod="workload",uid="{phase_uid}",phase="{phase}"}}'
                    ),
                    "values": phase_values,
                }
            )
        cases.append(
            {
                "name": name,
                "interval": "1m",
                "input_series": series,
                "promql_expr_test": [
                    {
                        "expr": (
                            'count(ALERTS{alertname="KubeContainerWaiting",'
                            'alertstate="firing"}) or vector(0)'
                        ),
                        "eval_time": when,
                        "exp_samples": [{"labels": "{}", "value": count}],
                    }
                    for when, count in checks
                ],
            }
        )

    for namespace in ("ihv-cenic", "nrp-thingsboard"):
        for phase in ("Succeeded", "Failed"):
            case(
                f"exclude {namespace} {phase}",
                namespace=namespace,
                phase=phase,
                checks=(("61m", 0),),
            )
    for phase in ("Running", "Pending", "Unknown"):
        case(f"retain {phase}", phase=phase)
    case("retain missing phase", phase=None)
    case("ignore inactive terminal phase", phase="Failed", phase_values="0+0x70")
    case("retain unrelated namespace", namespace="other-tenant", phase="Failed")
    case("retain reused Pod name", phase="Failed", phase_uid="old")
    case("retain other cluster identity", phase="Failed", phase_cluster="other")
    case("retain crash-loop exclusion", reason="CrashLoopBackOff", checks=(("61m", 0),))
    case("retain zero waiting exclusion", waiting_values="0+0x70", checks=(("61m", 0),))
    case("retain one-hour delay", phase="Pending", checks=(("59m", 0), ("61m", 1)))
    case(
        "resolve on terminal transition",
        phase="Failed",
        phase_values="0+0x61 1+0x8",
        checks=(("61m", 1), ("63m", 0)),
    )

    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {"rule_files": [str(RULES)], "evaluation_interval": "30s", "tests": cases}
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
