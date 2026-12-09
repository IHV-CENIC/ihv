"""Shared Prometheus alert fixtures and the promtool replay for alert rule suites."""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

import yaml


def batch_failure_alert() -> dict[str, Any]:
    """Return one owned terminal failure with a stable observation identity."""
    return {
        "labels": {
            "alertname": "IHVBatchJobFailed",
            "namespace": "ihv-cenic",
            "team": "ihv",
            "job_name": "video-splat-recovery-test",
        },
        "activeAt": "2026-11-17T17:00:00Z",
    }


def controller_rejection_event(
    event_uid: str = "event-a", job_uid: str = "job-a"
) -> dict[str, Any]:
    """Return a native Job controller rejection."""
    return {
        "metadata": {
            "uid": event_uid,
            "namespace": "ihv-cenic",
            "creationTimestamp": "2026-11-26T14:50:00Z",
        },
        "involvedObject": {
            "kind": "Job",
            "name": "colmap-sfm-test",
            "namespace": "ihv-cenic",
            "uid": job_uid,
        },
        "reason": "FailedCreate",
        "reportingComponent": "job-controller",
        "message": "Quota rejected the Pod.",
    }


__all__ = [
    "FakeAlertStateStore",
    "batch_failure_alert",
    "controller_rejection_event",
    "firing_alert",
    "promtool_series",
    "replay_alert_rule",
    "replay_promql",
]


class FakeAlertStateStore:
    """Hold bridge alert state in memory, as the CronJob annotation store does.

    Attributes:
        state: Current alert state, replaced by a deep copy on each write.
    """

    def __init__(self, state: dict[str, object] | None = None) -> None:
        """Store a deep copy of the starting state, or an empty state.

        Args:
            state: Starting alert state. ``None`` selects an empty version 1 state.
        """
        self.state = json.loads(json.dumps(state or {"version": 1, "resources": {}}))

    def load(self) -> dict[str, object]:
        """Return a deep copy of the current alert state.

        Returns:
            A copy that the caller can change without changing the store.
        """
        return json.loads(json.dumps(self.state))

    def write(self, state: dict[str, object]) -> None:
        """Replace the current state with a deep copy of ``state``.

        Args:
            state: Alert state to keep.
        """
        self.state = json.loads(json.dumps(state))


def firing_alert(
    name: str,
    *,
    state: str = "firing",
    namespace: str = "nrp-thingsboard",
    team: str = "ihv",
    pod: str = "influxdb-standby-0",
    severity: str = "warning",
) -> dict[str, object]:
    """Build one alert series in the shape the Prometheus API returns.

    The defaults describe an owned IHV alert that the bridge selects, so a test
    that changes one label can show exactly which label decides the outcome.

    Args:
        name: Value of the ``alertname`` label.
        state: Alert state, such as ``firing`` or ``pending``.
        namespace: Namespace label the bridge matches against its owned list.
        team: Team label the bridge matches against its owned team.
        pod: Pod label that gives the alert series its stable name.
        severity: Severity label. Only ``critical`` alerts get immediate messages.

    Returns:
        One alert record with labels, annotations, state, and activation time.
    """

    return {
        "labels": {
            "alertname": name,
            "namespace": namespace,
            "team": team,
            "severity": severity,
            "pod": pod,
        },
        "annotations": {"summary": "summary", "description": "description"},
        "state": state,
        "activeAt": "2026-08-21T02:00:00Z",
        "value": "1",
    }


def promtool_series(name: str, labels: Mapping[str, str]) -> str:
    """Return one promtool input series name with its labels, such as ``up{job="api"}``."""
    return name + "{" + ",".join(f'{key}="{value}"' for key, value in labels.items()) + "}"


def replay_alert_rule(
    tmp_path: Path,
    rule: dict[str, Any],
    inputs: list[dict[str, str]],
    expected: list[dict[str, Any]],
    eval_time: str,
    *,
    recording_rules: tuple[dict[str, Any], ...] = (),
) -> None:
    """Replay one maintained alert rule with promtool and fail on a different result.

    The replay samples each input series once a minute. promtool compares the alerts that
    fire at ``eval_time`` with ``expected``, including their labels and annotations.

    Args:
        tmp_path: Folder for the rule and replay files.
        rule: The alert rule as the manifest holds it.
        inputs: promtool input series, each with ``series`` and ``values``.
        expected: promtool ``exp_alerts`` entries. An empty list means no alert fires.
        eval_time: Replay time at which promtool compares the alerts, such as ``30m``.
        recording_rules: Recording rules that the alert expression reads.

    Raises:
        AssertionError: promtool is missing, or the replay result is different from
            ``expected``.
    """

    rules = tmp_path / "rules.yaml"
    rules.write_text(
        yaml.safe_dump({"groups": [{"name": "replay", "rules": [*recording_rules, rule]}]})
    )
    _run_promtool_test(
        tmp_path,
        [str(rules)],
        inputs,
        {
            "alert_rule_test": [
                {"eval_time": eval_time, "alertname": rule["alert"], "exp_alerts": expected}
            ]
        },
    )


def replay_promql(
    tmp_path: Path,
    expr: str,
    inputs: list[dict[str, str]],
    expected: list[dict[str, Any]],
    eval_time: str,
) -> None:
    """Evaluate one PromQL expression with promtool and fail on a different result.

    Args:
        tmp_path: Folder for the replay file.
        expr: The PromQL expression that a check or a rule sends.
        inputs: promtool input series, each with ``series`` and ``values``. Each series
            has one sample a minute.
        expected: promtool ``exp_samples`` entries, each with ``labels`` and ``value``.
        eval_time: Replay time at which promtool evaluates the expression, such as ``2m``.

    Raises:
        AssertionError: promtool is missing, or the result is different from ``expected``.
    """

    _run_promtool_test(
        tmp_path,
        [],
        inputs,
        {
            "promql_expr_test": [
                {"expr": expr, "eval_time": eval_time, "exp_samples": expected}
            ]
        },
    )


def _run_promtool_test(
    tmp_path: Path,
    rule_files: list[str],
    inputs: list[dict[str, str]],
    test: dict[str, Any],
) -> None:
    """Replay the inputs at one sample a minute in one promtool test, and fail on any error."""

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for PromQL replay"
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": rule_files,
                "evaluation_interval": "1m",
                "tests": [{"interval": "1m", "input_series": inputs, **test}],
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
