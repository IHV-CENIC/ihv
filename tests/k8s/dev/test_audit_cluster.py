"""Complete cluster-audit command output and failure behavior with isolated kubectl."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import json
import subprocess
from typing import Any

import pytest

from common.io import kubectl
from k8s.dev import audit_cluster


AuditOutcome = tuple[int, str, str, list[tuple[list[str], dict[str, Any]]]]
AuditRunner = Callable[..., AuditOutcome]


@pytest.fixture
def run_audit(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> AuditRunner:
    """Run the public command at a fixed time with supplied Kubernetes responses."""

    events: list[str] = []

    class Clock:
        @staticmethod
        def now(zone: timezone) -> datetime:
            events.append("clock")
            return datetime(2026, 5, 29, 12, tzinfo=timezone.utc)

    monkeypatch.setattr(audit_cluster, "datetime", Clock)

    def run(
        items: list[Any],
        *args: str,
        failure: OSError | subprocess.CompletedProcess[str] | None = None,
        payload: str | None = None,
    ) -> AuditOutcome:
        calls: list[tuple[list[str], dict[str, Any]]] = []
        events.clear()

        def command(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            events.append("query")
            calls.append((argv, kwargs))
            if isinstance(failure, OSError):
                raise failure
            if failure is not None:
                return failure
            stdout = json.dumps({"items": items}) if payload is None else payload
            return subprocess.CompletedProcess(argv, 0, stdout, "")

        monkeypatch.setattr(kubectl, "run_text_command", command)
        monkeypatch.setattr("sys.argv", ["audit_cluster", *args])
        code = audit_cluster.main()
        assert events == ["clock", *(["query"] * len(calls))]
        captured = capsys.readouterr()
        return code, captured.out, captured.err, calls

    return run


def _item(
    created: str = "2026-05-25T12:00:00Z",
    *,
    status: dict[str, Any] | None = None,
    spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Supply named resource metadata and optional Kubernetes state."""
    return {
        "metadata": {"name": "resource", "creationTimestamp": created},
        "status": status or {},
        "spec": spec or {},
    }


def test_default_resource_order_uses_title_registry(run_audit: AuditRunner) -> None:
    """Query every supported kind once in title-registry order."""
    code, out, err, calls = run_audit([])
    kinds = [argv[4] for argv, _kwargs in calls]
    assert kinds == ["pods", "jobs", "deployments", "cronjobs", "statefulsets"]
    assert kinds == list(audit_cluster.RESOURCE_TITLES)
    assert code == 0 and err == ""
    assert out.endswith("Stale resources older than 3d: 0 (namespace: ihv-cenic)\n")
    assert out.count("(none)") == 5


def test_complete_audit_prints_exact_stale_pod_table(run_audit: AuditRunner) -> None:
    """Keep UTC display, computed age, columns, and stale marker in complete output."""
    code, out, err, calls = run_audit([_item(status={"phase": "Running"})], "--kind", "pods")
    assert code == 0 and err == ""
    assert out == (
        "=== PODS ===\n"
        "NAME      DETAILS  CREATED              AGE  OLD\n"
        "resource  Running  2026-05-25 12:00Z  4d 0h  yes\n\n"
        "Stale resources older than 3d: 1 (namespace: ihv-cenic)\n"
    )
    assert calls[0][0] == ["kubectl", "-n", "ihv-cenic", "get", "pods", "-o", "json"]


@pytest.mark.parametrize(
    "created,threshold,age,stale",
    [
        ("2026-05-29T12:05:00Z", "3", "0m", 0),
        ("2026-05-29T02:00:00-07:00", "0.125", "3h 0m", 1),
        ("2026-05-29T11:59:59Z", "3", "0m", 0),
        ("2026-05-27T09:00:00Z", "3", "2d 3h", 0),
    ],
)
def test_complete_audit_normalizes_age_and_threshold(
    run_audit: AuditRunner, created: str, threshold: str, age: str, stale: int
) -> None:
    """Clamp future clocks, normalize offsets, and retain inclusive stale thresholds."""
    code, out, err, _calls = run_audit(
        [_item(created)], "--kind", "pods", "--threshold-days", threshold
    )
    assert code == 0 and err == ""
    assert age in out
    assert f"Stale resources older than {float(threshold):g}d: {stale}" in out


@pytest.mark.parametrize(
    "kind,status,spec,details",
    [
        ("pods", {}, {}, "Unknown"),
        (
            "jobs",
            {
                "conditions": [
                    {"type": "Failed", "status": "True"},
                    {"type": "Complete", "status": "True"},
                    {"status": "True"},
                ]
            },
            {},
            "Complete",
        ),
        (
            "jobs",
            {"active": 2, "succeeded": 1, "failed": 3},
            {},
            "active=2 succeeded=1 failed=3",
        ),
        ("deployments", {"readyReplicas": 2}, {"replicas": 3}, "ready=2/3"),
        ("statefulsets", {"replicas": 2}, {}, "ready=0/2"),
        ("cronjobs", {}, {"schedule": "0 2 * * *"}, "0 2 * * * | active | last=never"),
        (
            "cronjobs",
            {"lastScheduleTime": "2026-05-29T02:00:00-07:00"},
            {"suspend": True},
            "<unknown> | suspended | last=2026-05-29 09:00Z",
        ),
    ],
)
def test_complete_audit_renders_resource_status(
    run_audit: AuditRunner,
    kind: str,
    status: dict[str, Any],
    spec: dict[str, Any],
    details: str,
) -> None:
    """Retain status-specific details through complete report rendering."""
    code, out, err, _calls = run_audit([_item(status=status, spec=spec)], "--kind", kind)
    assert code == 0 and err == ""
    assert details in out


def test_repeated_kinds_are_deduplicated_and_rows_sorted(run_audit: AuditRunner) -> None:
    """Preserve first-kind order and chronological row order for a custom namespace."""
    newer = _item("2026-05-29T10:00:00Z")
    newer["metadata"]["name"] = "newer"
    older = _item()
    older["metadata"]["name"] = "older"
    code, out, err, calls = run_audit(
        [newer, older, None],
        "--kind",
        "jobs",
        "--kind",
        "jobs",
        "--kind",
        "pods",
        "--namespace",
        "test",
    )
    assert code == 0 and err == ""
    assert [argv[4] for argv, _kwargs in calls] == ["jobs", "pods"]
    assert all(argv[2] == "test" for argv, _kwargs in calls)
    assert out.index("older") < out.index("newer")


@pytest.mark.parametrize(
    "payload,message",
    [
        ("bad JSON", "kubectl returned invalid JSON:"),
        ('{"items": {"bad": true}}', "kubectl returned malformed items payload for pods"),
        ("[]", "kubectl returned malformed items payload for pods"),
        ("", "kubectl returned malformed items payload for pods"),
        (
            '{"items": [{"metadata": {"name": "missing"}}]}',
            "Resource missing is missing metadata.creationTimestamp",
        ),
        (
            '{"items": [{"metadata": {"creationTimestamp": "bad time"}}]}',
            "Invalid isoformat string:",
        ),
    ],
)
def test_invalid_responses_fail_without_partial_report(
    run_audit: AuditRunner, payload: str, message: str
) -> None:
    """Keep malformed data on the command's existing error path."""
    code, out, err, _calls = run_audit([], "--kind", "pods", payload=payload)
    assert code == 1 and out == ""
    assert message in err


@pytest.mark.parametrize(
    "failure,expected_code,message",
    [
        (FileNotFoundError("missing kubectl"), 1, "missing kubectl\n"),
        (subprocess.CompletedProcess(["kubectl"], 7, "fallback", "denied"), 7, "denied"),
        (subprocess.CompletedProcess(["kubectl"], 8, "fallback", ""), 8, "fallback"),
    ],
)
def test_kubectl_failures_preserve_exit_code_and_error(
    run_audit: AuditRunner,
    failure: OSError | subprocess.CompletedProcess[str],
    expected_code: int,
    message: str,
) -> None:
    """Keep missing-command and subprocess errors without a success report."""
    code, out, err, _calls = run_audit([], "--kind", "pods", failure=failure)
    assert code == expected_code and out == "" and err == message
