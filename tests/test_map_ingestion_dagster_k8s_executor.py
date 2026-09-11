"""Regression coverage for terminal-aware Dagster Kubernetes step health."""

from __future__ import annotations

from types import SimpleNamespace

import pytest


def test_k8s_step_health_waits_for_a_terminal_job_failure() -> None:
    """A failed pod must not defeat a Kubernetes Job's remaining backoff retries."""

    pytest.importorskip("dagster")
    pytest.importorskip("dagster_k8s")
    from ingestion.dagster.dagster_k8s_executor import job_status_has_terminal_failure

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


@pytest.mark.parametrize("completed", [False, True])
def test_successful_replacement_job_requires_a_finished_dagster_step(completed) -> None:
    """A no-op replacement must not keep a previously started step alive forever."""
    from unittest.mock import Mock

    dagster = pytest.importorskip("dagster")
    pytest.importorskip("dagster_k8s")
    from dagster._core.events import DagsterEvent, DagsterEventType, StepSuccessData

    from ingestion.dagster.dagster_k8s_executor import (
        _check_step_health_after_kubernetes_retries,
    )

    @dagster.op
    def extract():
        return 1

    @dagster.job
    def sample():
        extract()

    with dagster.DagsterInstance.ephemeral() as instance:
        run = instance.create_run_for_job(sample)
        instance.report_dagster_event(
            DagsterEvent(
                event_type_value=DagsterEventType.STEP_START.value,
                job_name=sample.name,
                step_key="extract",
            ),
            run.run_id,
        )
        if completed:
            instance.report_dagster_event(
                DagsterEvent(
                    event_type_value=DagsterEventType.STEP_SUCCESS.value,
                    job_name=sample.name,
                    step_key="extract",
                    event_specific_data=StepSuccessData(duration_ms=1.0),
                ),
                run.run_id,
            )
        handler = Mock()
        handler._get_step_key.return_value = "extract"
        handler._get_k8s_step_job_name.return_value = "replacement-job"
        handler._get_container_context.return_value = SimpleNamespace(namespace="test")
        handler._api_client.get_job_status.return_value = SimpleNamespace(
            conditions=[SimpleNamespace(type="Complete", status="True")],
            succeeded=1,
            failed=1,
        )
        context = SimpleNamespace(
            instance=instance,
            execute_step_args=SimpleNamespace(run_id=run.run_id),
        )
        result = _check_step_health_after_kubernetes_retries(handler, context)
        assert result.is_healthy is completed
        if not completed:
            assert "without a terminal Dagster step event" in result.unhealthy_reason
        handler._api_client.get_pods_in_job.assert_not_called()
