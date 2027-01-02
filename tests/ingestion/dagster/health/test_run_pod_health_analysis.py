"""Direct-owner coverage for Dagster run-pod freshness and health policy."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from ingestion.dagster.health import run_pod_freshness as freshness
from ingestion.dagster.health import run_pod_health as health
from tests.support.jwt_test_support import unsigned_jwt

REPO_ROOT = Path(__file__).resolve().parents[4]
SHELL_WRAPPER = REPO_ROOT / "ingestion/dagster/health/check_run_pods.sh"
FRESHNESS_ANALYZER = REPO_ROOT / "ingestion/dagster/health/run_pod_freshness.py"
HEALTH_ANALYZER = REPO_ROOT / "ingestion/dagster/health/run_pod_health.py"
HEALTH_CLI = REPO_ROOT / "ingestion/dagster/health/run_pod_health_cli.py"


def test_dagster_health_suites_share_unsigned_jwt_support() -> None:
    """Keep projected-token fixture encoding in one test-support owner."""

    for relative_path in (
        "tests/ingestion/dagster/health/test_run_pod_health_analysis.py",
        "tests/ingestion/dagster/health/test_run_pod_health_auth.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "from tests.support.jwt_test_support import unsigned_jwt" in source
        assert "def " + "_unsigned_jwt" not in source
        assert "urlsafe_" + "b64encode" not in source


def test_projected_token_state_classifies_age_expiry_and_opaque_tokens(
    tmp_path: Path,
) -> None:
    """Keep delayed-health-pod token decisions deterministic and local."""
    token_path = tmp_path / "token"
    now_epoch = 1_700_000_000

    token_path.write_text(
        unsigned_jwt({"iat": now_epoch - 100, "exp": now_epoch + 3_600}),
        encoding="utf-8",
    )
    assert (
        freshness.projected_token_state(
            token_path,
            max_age_seconds=300,
            now_epoch=now_epoch,
        )
        == "current"
    )

    token_path.write_text(
        unsigned_jwt({"iat": now_epoch - 1_000, "exp": now_epoch + 3_600}),
        encoding="utf-8",
    )
    assert (
        freshness.projected_token_state(
            token_path,
            max_age_seconds=300,
            now_epoch=now_epoch,
        )
        == "too-old"
    )

    token_path.write_text(
        unsigned_jwt({"iat": now_epoch - 100, "exp": now_epoch}),
        encoding="utf-8",
    )
    assert (
        freshness.projected_token_state(
            token_path,
            max_age_seconds=300,
            now_epoch=now_epoch,
        )
        == "expired"
    )

    token_path.write_text("opaque-service-account-token", encoding="utf-8")
    assert (
        freshness.projected_token_state(
            token_path,
            max_age_seconds=300,
            now_epoch=now_epoch,
        )
        == "opaque"
    )


def test_scheduled_job_state_classifies_job_and_pod_schedule_suffixes() -> None:
    """Identify obsolete CronJob invocations independently of token issue time."""
    now_epoch = 1_700_000_000

    assert (
        freshness.scheduled_job_state(
            "map-dagster-run-pod-health-28333333",
            max_age_seconds=600,
            now_epoch=now_epoch,
        )
        == "current"
    )
    assert (
        freshness.scheduled_job_state(
            "map-dagster-run-pod-health-28333320-krkmf",
            max_age_seconds=600,
            now_epoch=now_epoch,
        )
        == "too-old"
    )
    assert (
        freshness.scheduled_job_state(
            "map-dagster-run-pod-health-manual",
            max_age_seconds=600,
            now_epoch=now_epoch,
        )
        == "unknown"
    )


def test_health_problems_ignores_terminating_pods_and_reports_unknown_phase() -> None:
    """Preserve replacement-concurrency handling and unknown-phase diagnostics."""
    now = datetime.fromtimestamp(1_700_000_000, timezone.utc)
    pods = [
        {
            "metadata": {
                "name": "terminating-run",
                "deletionTimestamp": "2023-11-14T22:13:00Z",
            },
            "status": {"phase": "Unknown"},
        },
        {
            "metadata": {"name": "unknown-run"},
            "status": {"phase": "Unknown"},
        },
    ]

    assert health.health_problems(
        pods,
        events=[],
        now=now,
        max_pending_seconds=900,
    ) == ["pod/unknown-run phase=Unknown"]


@pytest.mark.parametrize(
    ("age_seconds", "node_name", "expected"),
    [
        (899, "test-node", []),
        (
            900,
            "test-node",
            [
                "pod/pending-run phase=Pending age_seconds=900 reason=StartupPending "
                "node=test-node"
            ],
        ),
        (900, "", []),
    ],
)
def test_health_problems_reports_assigned_pending_pod_at_startup_limit(
    age_seconds: int, node_name: str, expected: list[str]
) -> None:
    """Report a launcher stalled after assignment even without a Warning event."""
    now_epoch = 1_700_000_000
    pod = {
        "metadata": {
            "name": "pending-run",
            "creationTimestamp": datetime.fromtimestamp(
                now_epoch - age_seconds, timezone.utc
            ).isoformat(),
        },
        "spec": {"nodeName": node_name},
        "status": {
            "phase": "Pending",
            "containerStatuses": [
                {"name": "dagster", "state": {"waiting": {"reason": "ContainerCreating"}}}
            ],
        },
    }

    assert (
        health.health_problems(
            [pod],
            events=[],
            now=datetime.fromtimestamp(now_epoch, timezone.utc),
            max_pending_seconds=900,
        )
        == expected
    )


def test_a_bound_pending_pod_names_its_node_and_not_its_old_scheduling_failure() -> None:
    """Report a bound Pod by its node, without the scheduler's events from before the bind.

    On January 2 two step Pods waited 20 minutes for the kubelet of a node that was going
    NotReady. The report gave their FailedScheduling event from before the bind, so it blamed
    the cluster's CPU and did not name the node.
    """
    now = datetime(2027, 1, 2, 3, 40, 11, tzinfo=timezone.utc)
    pod = {
        "metadata": {
            "name": "step",
            "uid": "pod-uid",
            "creationTimestamp": "2027-01-02T03:20:18Z",
        },
        "spec": {"nodeName": "flapping.example"},
        "status": {
            "phase": "Pending",
            "conditions": [{"type": "PodScheduled", "status": "True"}],
        },
    }
    failed_scheduling = {
        "lastTimestamp": "2027-01-02T03:20:40Z",
        "involvedObject": {"kind": "Pod", "name": "step", "uid": "pod-uid"},
        "type": "Warning",
        "reason": "FailedScheduling",
        "message": "0/541 nodes are available: 125 Insufficient cpu.",
    }

    assert health.health_problems(
        [pod], events=[failed_scheduling], now=now, max_pending_seconds=900
    ) == [
        "pod/step phase=Pending age_seconds=1193 reason=StartupPending node=flapping.example"
    ]


def test_token_state_cli_preserves_shell_facing_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Expose the token classifier through the package-free command line."""
    token_path = tmp_path / "token"
    token_path.write_text(
        unsigned_jwt({"iat": 1_699_999_900, "exp": 1_700_003_600}),
        encoding="utf-8",
    )

    assert freshness.main(["token-state", str(token_path), "300", "1700000000"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "current\n"
    assert captured.err == ""


def test_schedule_state_cli_preserves_shell_facing_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Expose the scheduled-run classifier through the package-free command line."""
    assert (
        freshness.main(
            [
                "schedule-state",
                "map-dagster-run-pod-health-28333320-krkmf",
                "600",
                "1700000000",
            ]
        )
        == 0
    )
    captured = capsys.readouterr()
    assert captured.out == "too-old\n"
    assert captured.err == ""


def test_health_cli_preserves_shell_facing_diagnostics(tmp_path: Path) -> None:
    """Exercise the same flat-file import and output contract used by the ConfigMap."""
    for source in (HEALTH_ANALYZER, HEALTH_CLI):
        (tmp_path / source.name).write_bytes(source.read_bytes())
    pods_path = tmp_path / "pods.json"
    events_path = tmp_path / "events.json"
    pods_path.write_text(
        json.dumps(
            {
                "items": [
                    {
                        "metadata": {"name": "unknown-run"},
                        "status": {"phase": "Unknown"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    events_path.write_text('{"items": []}', encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(tmp_path / HEALTH_CLI.name),
            str(pods_path),
            str(events_path),
            "900",
            "1700000000",
            "2023-11-14T22:13:20Z",
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == (
        "Dagster run pod health check found 1 issue(s) at 2023-11-14T22:13:20Z:\n"
        "- pod/unknown-run phase=Unknown\n"
    )


def test_shell_wrapper_delegates_to_direct_policy_owners() -> None:
    """Keep Kubernetes transport, freshness policy, and health policy separate."""
    source = SHELL_WRAPPER.read_text(encoding="utf-8")
    freshness_source = FRESHNESS_ANALYZER.read_text(encoding="utf-8")
    health_source = HEALTH_ANALYZER.read_text(encoding="utf-8")
    health_cli_source = HEALTH_CLI.read_text(encoding="utf-8")

    assert "run_pod_health_cli.py" in source
    assert "run_pod_freshness.py" in source
    assert '"${health_analyzer}"' in source
    assert '"${freshness_analyzer}"' in source
    assert "schedule-state" in source
    assert "token-state" in source
    assert "<<'PY'" not in source
    assert "def health_problems" not in source
    assert "from __future__ import annotations" not in source
    assert "def projected_token_state" in freshness_source
    assert "def scheduled_job_state" in freshness_source
    assert "def _state_command" in freshness_source
    assert freshness_source.count("return _state_command(") == 2
    assert "def projected_token_state" not in health_source
    assert "def scheduled_job_state" not in health_source
    assert "from run_pod_health import health_problems" in health_cli_source
    assert "def main" in health_cli_source
    assert "def main" not in health_source
    assert health.__all__ == ["health_problems"]
    assert freshness.__all__ == [
        "main",
        "projected_token_state",
        "scheduled_job_state",
    ]
