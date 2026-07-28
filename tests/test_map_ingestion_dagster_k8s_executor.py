"""Regression coverage for terminal-aware Dagster Kubernetes step health."""

from __future__ import annotations

from types import SimpleNamespace

import pytest


def test_k8s_step_health_waits_for_a_terminal_job_failure() -> None:
    """A failed pod must not defeat a Kubernetes Job's remaining backoff retries."""

    pytest.importorskip("dagster")
    pytest.importorskip("dagster_k8s")
    from map.ingestion.dagster_k8s_executor import job_status_has_terminal_failure

    retrying = SimpleNamespace(
        active=1,
        failed=1,
        conditions=[],
    )
    retry_gap = SimpleNamespace(
        active=0,
        failed=1,
        conditions=[],
    )
    eventually_complete = SimpleNamespace(
        active=0,
        failed=1,
        succeeded=1,
        conditions=[SimpleNamespace(type="Complete", status="True")],
    )
    terminal_failure = SimpleNamespace(
        active=0,
        failed=3,
        conditions=[SimpleNamespace(type="FailureTarget", status="True")],
    )

    assert job_status_has_terminal_failure(retrying) is False
    assert job_status_has_terminal_failure(retry_gap) is False
    assert job_status_has_terminal_failure(eventually_complete) is False
    assert job_status_has_terminal_failure(terminal_failure) is True
