"""Report failed and late data-protection Jobs without sending any message."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from storage.recovery.protection import data_protection_jobs as check
from tests.support.k8s_manifest_support import manifest_documents
from tests.support.subprocess_test_support import (
    RecordingTextCommandRunner,
    SequencedTextCommandRunner,
    TextCommandResult,
)


NOW = datetime(2026, 12, 2, 8, 30, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[4]


def _job(
    name: str,
    *,
    owner: str | None = None,
    conditions: tuple[tuple[str, str], ...] = (),
    active: int = 0,
    started: datetime | None = None,
    deadline: int | None = 259200,
    suspend: bool = False,
    failed_pods: int = 0,
    completed: datetime | None = None,
    parent: str = "parent",
) -> dict[str, Any]:
    """Return a Job with the given controller, terminal conditions, Pod counts, and timing."""
    metadata: dict[str, Any] = {"name": name, "uid": f"{name}-uid"}
    if owner is not None:
        metadata["ownerReferences"] = [{"kind": owner, "name": parent, "controller": True}]
    status: dict[str, Any] = {
        "conditions": [
            {
                "type": kind,
                "status": "True",
                "reason": reason,
                "lastTransitionTime": "2026-12-02T01:41:09Z",
            }
            for kind, reason in conditions
        ]
    }
    if active:
        status["active"] = active
    if started is not None:
        status["startTime"] = started.isoformat()
    if failed_pods:
        status["failed"] = failed_pods
    if completed is not None:
        status["completionTime"] = completed.isoformat()
    spec: dict[str, Any] = {"suspend": suspend}
    if deadline is not None:
        spec["activeDeadlineSeconds"] = deadline
    return {"metadata": metadata, "spec": spec, "status": status}


def test_failed_and_late_jobs_are_findings_and_others_are_not() -> None:
    """Report a failed Job and an active Job past 80% of its deadline, from any owner."""
    jobs = [
        _job(
            "ihv-pacific-seed-copy-20261129-b31405d2",
            conditions=(("FailureTarget", "DeadlineExceeded"), ("Failed", "DeadlineExceeded")),
        ),
        _job("ihv-data-mirror-east-29936773", owner="CronJob", conditions=(("Complete", ""),)),
        _job("late-copy", active=1, started=NOW - timedelta(hours=60)),
        _job("early-copy", active=1, started=NOW - timedelta(hours=10)),
        _job("held-seed-copy", suspend=True),
        _job("no-deadline-copy", active=1, started=NOW - timedelta(days=9), deadline=None),
    ]
    assert check.findings(jobs, now=NOW, near_deadline=0.8) == [
        {
            "name": "ihv-pacific-seed-copy-20261129-b31405d2",
            "uid": "ihv-pacific-seed-copy-20261129-b31405d2-uid",
            "owner": "none",
            "state": "failed",
            "reason": "DeadlineExceeded",
            "at": "2026-12-02T01:41:09Z",
        },
        {
            "name": "late-copy",
            "uid": "late-copy-uid",
            "owner": "none",
            "state": "near-deadline",
            "deadlineUsed": 0.833,
            "failedPods": 0,
            "at": "2026-12-02T20:30:00+00:00",
        },
    ]


def test_a_job_that_needed_a_retry_is_a_finding() -> None:
    """A retry hides a failed Pod, and NRP removes that Pod within hours.

    The check reports it so that a reviewer saves its log. A Job near its deadline reports
    that state first.
    """
    start = NOW - timedelta(hours=2)
    jobs = [
        _job(
            "qdrant-snapshot-east-1",
            owner="CronJob",
            conditions=(("Complete", ""),),
            started=start,
            failed_pods=1,
            completed=NOW - timedelta(hours=1),
        ),
        _job("copy-on-second-pod", active=1, started=start, failed_pods=2),
        _job("late-retried-copy", active=1, started=NOW - timedelta(hours=60), failed_pods=1),
        _job(
            "failed-after-retries",
            conditions=(("Failed", "BackoffLimitExceeded"),),
            failed_pods=7,
        ),
    ]
    assert [
        (row["name"], row["state"], row.get("failedPods"), row["at"])
        for row in check.findings(jobs, now=NOW, near_deadline=0.8)
    ] == [
        ("copy-on-second-pod", "retried", 2, start.isoformat()),
        ("failed-after-retries", "failed", None, "2026-12-02T01:41:09Z"),
        ("late-retried-copy", "near-deadline", 1, "2026-12-02T20:30:00+00:00"),
        ("qdrant-snapshot-east-1", "retried", 1, (NOW - timedelta(hours=1)).isoformat()),
    ]


def test_cronjob_owned_failure_names_its_owner() -> None:
    """Name CronJob as the owner of a failed Job that a CronJob controls."""
    job = _job(
        "ihv-alert-audit-backup-central-1", owner="CronJob", conditions=(("Failed", "X"),)
    )
    (finding,) = check.findings([job], now=NOW, near_deadline=0.8)
    assert finding["owner"] == "CronJob" and finding["state"] == "failed"


def test_a_later_completed_run_of_the_same_cronjob_marks_a_failure_recovered() -> None:
    """Name the first later run that completed, and only for a run of the same CronJob."""
    failed_at = datetime(2026, 12, 2, 1, 41, 9, tzinfo=UTC)
    jobs = [
        _job("backup-1", owner="CronJob", parent="backup", conditions=(("Failed", "X"),)),
        _job(
            "backup-3",
            owner="CronJob",
            parent="backup",
            conditions=(("Complete", ""),),
            completed=failed_at + timedelta(hours=2),
        ),
        _job(
            "backup-2",
            owner="CronJob",
            parent="backup",
            conditions=(("Complete", ""),),
            completed=failed_at + timedelta(hours=1),
        ),
        _job(
            "backup-0",
            owner="CronJob",
            parent="backup",
            conditions=(("Complete", ""),),
            completed=failed_at - timedelta(hours=1),
        ),
        _job("copy-1", owner="CronJob", parent="copy", conditions=(("Failed", "X"),)),
        _job(
            "other-1",
            owner="CronJob",
            parent="other",
            conditions=(("Complete", ""),),
            completed=failed_at + timedelta(hours=1),
        ),
        _job("standalone", conditions=(("Failed", "X"),)),
    ]

    found = {row["name"]: row for row in check.findings(jobs, now=NOW, near_deadline=0.8)}

    assert found["backup-1"]["recoveredBy"] == {
        "name": "backup-2",
        "at": (failed_at + timedelta(hours=1)).isoformat(),
    }
    assert "recoveredBy" not in found["copy-1"]
    assert "recoveredBy" not in found["standalone"]


def test_check_writes_the_report_saves_logs_and_exits_one(tmp_path, monkeypatch) -> None:
    """Save the last log lines of each remaining Pod, and keep findings without Pods."""
    jobs = [
        _job("failed-with-pod", conditions=(("Failed", "BackoffLimitExceeded"),)),
        _job("failed-without-pod", conditions=(("Failed", "DeadlineExceeded"),)),
    ]
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_: Any) -> Any:
        calls.append(args)
        if args[3:5] == ["get", "jobs"]:
            assert args == [
                *["kubectl", "-n", "ihv-cenic", "get", "jobs"],
                *["-l", check.LABEL, "-o", "json"],
            ]
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps({"items": jobs}))
        if args[3:5] == ["get", "pods"]:
            uid = args[6].split("=", 1)[1]
            pod = {
                "metadata": {"name": "pod-a", "uid": "pod-a-uid"},
                "spec": {"nodeName": "fixture-node", "containers": [{"env": ["omit"]}]},
                "status": {"phase": "Failed", "reason": "Evicted"},
            }
            items = [pod] if uid == "failed-with-pod-uid" else []
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps({"items": items}))
        return subprocess.CompletedProcess(args, 0, stdout="last line\n")

    monkeypatch.setattr(check.kubectl, "run_text_command", fake_run)
    monkeypatch.setattr(check, "_now", lambda: NOW)
    report = tmp_path / "report.json"
    logs = tmp_path / "logs"
    assert check.main(["--output", str(report), "--log-dir", str(logs)]) == 1
    saved = json.loads(report.read_text())
    assert saved["checkedAt"] == NOW.isoformat() and saved["jobs"] == 2
    with_pod, without_pod = saved["findings"]
    assert with_pod["logs"] == [str(logs / "failed-with-pod-uid" / "pod-a.log")]
    assert (logs / "failed-with-pod-uid" / "pod-a.log").read_text() == "last line\n"
    assert without_pod["logs"] == []
    assert with_pod["pods"] == [
        {
            "name": "pod-a",
            "uid": "pod-a-uid",
            "node": "fixture-node",
            "status": {"phase": "Failed", "reason": "Evicted"},
        }
    ]
    assert without_pod["pods"] == []
    assert [
        "kubectl",
        "-n",
        "ihv-cenic",
        "logs",
        "pod-a",
        "--all-containers",
        "--timestamps",
        "--tail=200",
    ] in calls


def test_a_failed_log_read_keeps_the_text_kubectl_printed(tmp_path, monkeypatch) -> None:
    """A log read that exits with an error still saves its output and keeps the finding."""
    jobs = [_job("failed-with-pod", conditions=(("Failed", "BackoffLimitExceeded"),))]
    pods = {"items": [{"metadata": {"name": "pod-a"}}]}
    runner = SequencedTextCommandRunner(
        results=[
            TextCommandResult(stdout=json.dumps({"items": jobs})),
            TextCommandResult(stdout=json.dumps(pods)),
            TextCommandResult(returncode=1, stdout="partial\n", stderr="no container"),
        ]
    )
    monkeypatch.setattr(check.kubectl, "run_text_command", runner)
    monkeypatch.setattr(check, "_now", lambda: NOW)
    logs = tmp_path / "logs"
    report = tmp_path / "r.json"
    assert check.main(["--output", str(report), "--log-dir", str(logs)]) == 1
    assert (logs / "failed-with-pod-uid" / "pod-a.log").read_text() == "partial\n"
    (finding,) = json.loads(report.read_text())["findings"]
    assert finding["pods"][0]["logError"] == "no container"


def test_a_failed_pod_list_keeps_the_findings_and_error(tmp_path, monkeypatch) -> None:
    """Record a failed Pod query and continue to the other Jobs."""
    jobs = [
        _job("first", conditions=(("Failed", "DeadlineExceeded"),)),
        _job("second", conditions=(("Failed", "DeadlineExceeded"),)),
    ]
    runner = SequencedTextCommandRunner(
        results=[
            TextCommandResult(stdout=json.dumps({"items": jobs})),
            TextCommandResult(returncode=1, stderr="error listing Pods"),
            TextCommandResult(stdout='{"items": []}'),
        ]
    )
    monkeypatch.setattr(check.kubectl, "run_text_command", runner)
    report = tmp_path / "report.json"
    assert check.main(["--output", str(report), "--log-dir", str(tmp_path / "logs")]) == 1
    first, second = json.loads(report.read_text())["findings"]
    assert first["logs"] == []
    assert first["podListError"] == "error listing Pods"
    assert second["pods"] == []


def test_check_exits_zero_without_findings(tmp_path, monkeypatch) -> None:
    """Exit 0 and write an empty findings list when no Job needs attention."""
    monkeypatch.setattr(
        check.kubectl, "run_text_command", RecordingTextCommandRunner(stdout='{"items": []}')
    )
    assert check.main(["--output", str(tmp_path / "report.json")]) == 0
    assert json.loads((tmp_path / "report.json").read_text())["findings"] == []


def test_check_rejects_a_threshold_outside_zero_and_one(tmp_path) -> None:
    """Reject a ``--near-deadline`` fraction that is not above 0 and at most 1."""
    with pytest.raises(SystemExit):
        check.main(["--output", str(tmp_path / "r.json"), "--near-deadline", "1.5"])


def test_labeled_cronjobs_give_their_jobs_the_check_label() -> None:
    """The check selects Jobs, so a labeled CronJob must also label the Jobs it creates."""
    key, value = check.LABEL.split("=")
    names, unlabeled = [], []
    for path in sorted(
        [*(ROOT / "k8s").rglob("*.yaml"), *(ROOT / "storage/k8s").rglob("*.yaml")]
    ):
        for document in manifest_documents(path):
            if not isinstance(document, dict) or document.get("kind") != "CronJob":
                continue
            if (document["metadata"].get("labels") or {}).get(key) != value:
                continue
            template = document["spec"]["jobTemplate"]
            # A Job without labels of its own takes the labels of its Pod template.
            labels = (
                (template.get("metadata") or {}).get("labels")
                or (template["spec"]["template"].get("metadata") or {}).get("labels")
                or {}
            )
            names.append(document["metadata"]["name"])
            if labels.get(key) != value:
                unlabeled.append(document["metadata"]["name"])
    assert "regional-s3-artifacts-east" in names
    assert unlabeled == []
