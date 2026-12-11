"""Verify bounded namespace inventory without extending native cleanup commands."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from k8s.images import image_build_lifecycle as lifecycle
from k8s.images import image_push_pipeline as pipeline
from tests.support.shell_script_test_support import write_executable


@pytest.mark.parametrize("response_seconds", [0.05, 3])
def test_idle_inventory_allows_a_scaled_healthy_namespace_response(
    monkeypatch, tmp_path, response_seconds
):
    """Allow a healthy response longer than the old budget through the actual owner."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "kubectl",
        f"#!{sys.executable}\n"
        "import sys,time\n"
        "assert sys.argv[1:] in (\n"
        " ['--request-timeout=15s', '-n', 'tenant', 'get', 'jobs',\n"
        "  '--field-selector=status.successful!=1', '-o', 'json'],\n"
        " ['--request-timeout=15s', '-n', 'tenant', 'get', 'pods',\n"
        "  '--field-selector=status.phase!=Succeeded,status.phase!=Failed', '-o', 'json'],\n"
        ")\n"
        f"time.sleep({response_seconds})\n"
        "print('{\"items\": []}')\n",
    )
    monkeypatch.setenv("PATH", f"{fake_bin}:{os.environ['PATH']}")
    original_run = subprocess.run

    def scaled_run(arguments, **options):
        return original_run(arguments, **{**options, "timeout": options["timeout"] / 10})

    monkeypatch.setattr(lifecycle.subprocess, "run", scaled_run)
    lifecycle.NativeBuild("6066", "123", "tenant").require_idle()


def test_both_idle_inventories_use_the_larger_total_budget(monkeypatch):
    """Retain all owned Job and Pod observations with the original request bound."""
    calls = []

    def run(arguments, **options):
        calls.append((arguments, options))
        items = []
        if arguments[5] == "jobs":
            items = [
                {
                    "metadata": {"name": "ihv-review-6066-122", "uid": "original"},
                    "status": {"conditions": [{"type": "Complete", "status": "True"}]},
                }
            ]
        return subprocess.CompletedProcess(arguments, 0, stdout=json.dumps({"items": items}))

    monkeypatch.setattr(lifecycle.subprocess, "run", run)
    lifecycle.NativeBuild("6066", "123", "tenant").require_idle()
    assert [arguments[5] for arguments, _ in calls] == ["jobs", "pods"]
    assert all(options["timeout"] == 60 for _, options in calls)
    assert all(arguments[1] == "--request-timeout=15s" for arguments, _ in calls)


def test_inventory_expiry_still_blocks_publication(monkeypatch, tmp_path):
    """Leave a pending receipt and start no builder when inventory remains unavailable."""
    monkeypatch.setenv("CI_PROJECT_ID", "6066")
    monkeypatch.setenv("CI_JOB_ID", "123")
    monkeypatch.setenv("K8S_NAMESPACE", "tenant")
    monkeypatch.setattr(pipeline, "registry_digest", lambda reference: None)
    calls = []

    def expire(arguments, **options):
        calls.append(arguments)
        assert arguments[:6] == [
            "kubectl",
            "--request-timeout=15s",
            "-n",
            "tenant",
            "get",
            "jobs",
        ]
        raise subprocess.TimeoutExpired(arguments, options["timeout"])

    monkeypatch.setattr(lifecycle.subprocess, "run", expire)
    report = tmp_path / "review.json"
    with pytest.raises(subprocess.TimeoutExpired) as error:
        pipeline.publish(
            Path.cwd(),
            pipeline.PreparedImage(
                pipeline.IMAGES["operations"], tmp_path / "context.tgz", "a" * 64
            ),
            report,
        )
    assert error.value.timeout == 60
    assert len(calls) == 1
    receipt = json.loads(report.read_text())
    assert receipt["status"] == "pending"
    assert "native_job" not in receipt
    assert "immutable_image" not in receipt


def test_reconciliation_commands_keep_the_original_budget(monkeypatch, tmp_path):
    """Keep cancellation reads, logs, and UID-guarded mutation at twenty seconds."""
    for key, value in {
        "CI_PROJECT_ID": "6066",
        "CI_JOB_ID": "123",
        "K8S_NAMESPACE": "tenant",
    }.items():
        monkeypatch.setenv(key, value)
    build = lifecycle.NativeBuild.from_environment()
    report = tmp_path / "review.json"
    report.write_text(json.dumps({"status": "pending", "native_job": build.identity()}))
    calls = []
    reads = 0

    def run(arguments, **options):
        nonlocal reads
        calls.append((arguments, options))
        if arguments[4] == "logs":
            return subprocess.CompletedProcess(arguments, 0, stdout="retained log")
        if arguments[5] == "pods":
            payload = {"items": []}
        else:
            if arguments[4] == "get":
                reads += 1
            payload = {
                "metadata": {"name": build.name, "uid": "original"},
                "status": {
                    "conditions": [] if reads < 2 else [{"type": "Failed", "status": "True"}]
                },
            }
        return subprocess.CompletedProcess(arguments, 0, stdout=json.dumps(payload))

    monkeypatch.setattr(lifecycle.subprocess, "run", run)
    lifecycle.reconcile(report)
    assert any(arguments[4] == "patch" for arguments, _ in calls)
    assert all(options["timeout"] == 20 for _, options in calls)
    assert json.loads(report.read_text())["native_job_state"] == "terminal"
