"""Exercise the shared attachment alert candidate on real Prometheus rules."""

from pathlib import Path
from typing import Literal
import shutil
import subprocess

import pytest
import yaml


RULES = (
    Path(__file__).parents[2] / "k8s/monitoring/patches/volume-attachment-no-pod.rules.yaml"
)
TARGET = 'job="kube-state-metrics",instance="exporter",container="kube-rbac-proxy-main"'
HEALTHY = "1+0x25"
SHORT_GAP = "1+0x12 stale _ 1+0x10"
OUTAGE = "1+0x12 0 0 1+0x10"
ACTIVE_ALERT = 'alertname="VolumeAttachmentNoPod"'
ALERTS_BY_STATE = {"active": ACTIVE_ALERT, "firing": ACTIVE_ALERT + ',alertstate="firing"'}


def _attachment_case(
    name: str,
    *,
    samples: str = SHORT_GAP,
    up: str | None = OUTAGE,
    namespace: str = "ihv-cenic",
    pod: str | None = None,
    pod_node: str = "node",
    pod_phase: str = "Running",
    replacement_up: str | None = None,
    checks: tuple[tuple[str, Literal["active", "firing"], int], ...],
) -> dict[str, object]:
    claim = f'namespace="{namespace}",persistentvolumeclaim="claim"'
    series = [
        (
            "kube_volumeattachment_spec_source_persistentvolume"
            f'{{{TARGET},volumeattachment="attachment",volumename="volume"}}',
            samples,
        ),
        (
            f'kube_volumeattachment_info{{{TARGET},volumeattachment="attachment",node="node"}}',
            samples,
        ),
        (f'kube_persistentvolumeclaim_info{{{TARGET},{claim},volumename="volume"}}', samples),
    ]
    if up is not None:
        series.append((f"up{{{TARGET}}}", up))
    if pod is not None:
        pod_labels = f'{TARGET},namespace="{namespace}",pod="consumer",uid="pod-uid"'
        series.extend(
            (
                (
                    "kube_pod_spec_volumes_persistentvolumeclaims_info"
                    f'{{{pod_labels},persistentvolumeclaim="claim"}}',
                    pod,
                ),
                (f'kube_pod_info{{{pod_labels},node="{pod_node}"}}', pod),
                (f'kube_pod_status_phase{{{pod_labels},phase="{pod_phase}"}}', pod),
            )
        )
    if replacement_up is not None:
        series.append((f"up{{{TARGET.replace('exporter', 'replacement')}}}", replacement_up))
    return {
        "name": name,
        "interval": "1m",
        "input_series": [
            {"series": selector, "values": values} for selector, values in series
        ],
        "promql_expr_test": [
            {
                "expr": f"count(ALERTS{{{ALERTS_BY_STATE[state]}}}) or vector(0)",
                "eval_time": time,
                "exp_samples": [{"labels": "{}", "value": count}],
            }
            for time, state, count in checks
        ],
    }


def test_attachment_alert_through_main_exporter_restart(tmp_path: Path) -> None:
    """Bridge bounded gaps and use fresh mount and detach evidence when available."""
    promtool = shutil.which("promtool")
    if promtool is None:
        pytest.skip("promtool is required for attachment alert replay")

    cases = [
        _attachment_case(
            "retain pending timer", checks=(("14m", "active", 1), ("16m", "firing", 1))
        ),
        _attachment_case(
            "retain firing alert",
            samples="1+0x17 stale _ 1+0x5",
            up="1+0x17 0 0 1+0x5",
            checks=(("17m", "firing", 1), ("19m", "firing", 1), ("21m", "firing", 1)),
        ),
        _attachment_case(
            "keep 15-minute activation",
            samples=HEALTHY,
            up=HEALTHY,
            checks=(("14m", "firing", 0), ("16m", "firing", 1)),
        ),
        _attachment_case(
            "fresh mounted Pod clears", pod="_x15 1+0x10", checks=(("15m30s", "active", 0),)
        ),
        _attachment_case(
            "a consumer on another node cannot clear the attachment",
            pod=HEALTHY,
            pod_node="different-node",
            checks=(("14m", "active", 1), ("16m", "firing", 1)),
        ),
        _attachment_case(
            "a terminal Pod cannot clear the attachment",
            samples=HEALTHY,
            up=HEALTHY,
            pod=HEALTHY,
            pod_phase="Succeeded",
            checks=(("16m", "firing", 1),),
        ),
        _attachment_case(
            "fresh attachment removal clears",
            samples="1+0x12 stale",
            checks=(("16m", "active", 0),),
        ),
        _attachment_case(
            "long outage expires",
            samples="1+0x12 stale",
            up="1+0x12 0+0x10",
            checks=(("14m", "active", 1), ("17m", "active", 0)),
        ),
        _attachment_case(
            "scrape failure does not refresh fallback",
            samples="1+0x13 stale",
            up="1+0x12 0+0x10",
            checks=(("14m", "active", 1), ("16m", "active", 0)),
        ),
        _attachment_case(
            "missing health does not extend", up=None, checks=(("14m", "active", 0),)
        ),
        _attachment_case(
            "other tenant preserves original timer",
            namespace="other-tenant",
            checks=(("14m", "active", 0), ("16m", "firing", 0)),
        ),
        _attachment_case(
            "other tenant preserves claim-wide matching",
            samples=HEALTHY,
            up=HEALTHY,
            namespace="other-tenant",
            pod=HEALTHY,
            pod_node="different-node",
            checks=(("16m", "active", 0),),
        ),
        _attachment_case(
            "healthy replacement stops fallback",
            samples="1+0x12 stale",
            up="1+0x12 0+0x10",
            replacement_up="_x15 1+0x10",
            checks=(("14m", "active", 1), ("15m", "active", 0)),
        ),
        {
            "name": "ignore stale recording without a confirmed scrape failure",
            "interval": "1m",
            "input_series": [
                {
                    "series": (
                        "ihv:volume_attachment_no_pod:observed"
                        f'{{{TARGET},namespace="ihv-cenic"}}'
                    ),
                    "values": "1 _x4",
                },
            ],
            "promql_expr_test": [
                {
                    "expr": f"count(ALERTS{{{ACTIVE_ALERT}}}) or vector(0)",
                    "eval_time": "2m",
                    "exp_samples": [{"labels": "{}", "value": 0}],
                },
            ],
        },
    ]
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(RULES)],
                "evaluation_interval": "30s",
                "tests": cases,
            }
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
