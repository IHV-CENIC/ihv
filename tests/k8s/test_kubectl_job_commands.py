"""Tests for the shared kubectl Job command transport."""

from __future__ import annotations

import subprocess
from typing import Any

from k8s.jobs import kubectl_job_commands


def test_job_commands_share_namespace_and_manifest_transport(monkeypatch) -> None:
    """Build canonical kubectl Job reads and stdin-based creates."""

    calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_run(
        args: list[str],
        **kwargs: Any,
    ) -> subprocess.CompletedProcess[str]:
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(kubectl_job_commands, "run_text_command", fake_run)

    kubectl_job_commands.run_kubectl_job_get("ihv-cenic", "failed", check=True)
    kubectl_job_commands.run_kubectl_job_create(
        "ihv-cenic",
        {"metadata": {"name": "retry"}},
    )
    kubectl_job_commands.run_kubectl_job_list(
        "ihv-cenic", selector="app.kubernetes.io/part-of=ihv-data-protection", check=True
    )

    assert calls == [
        (
            ["kubectl", "-n", "ihv-cenic", "get", "job", "failed", "-o", "json"],
            {"check": True},
        ),
        (
            ["kubectl", "-n", "ihv-cenic", "create", "-f", "-"],
            {
                "check": False,
                "input_text": '{"metadata": {"name": "retry"}}',
            },
        ),
        (
            [
                "kubectl",
                "-n",
                "ihv-cenic",
                "get",
                "jobs",
                "-l",
                "app.kubernetes.io/part-of=ihv-data-protection",
                "-o",
                "json",
            ],
            {"check": True},
        ),
    ]
