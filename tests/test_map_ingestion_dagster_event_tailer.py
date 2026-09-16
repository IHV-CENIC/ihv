"""Replay delayed visibility of a terminal event through the real Dagster tailer."""

from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml


def test_run_launcher_tailer_recovers_a_late_visible_success(monkeypatch):
    """A later event must not make a delayed success permanently invisible."""
    dagster = pytest.importorskip("dagster")
    from dagster._core.events import DagsterEvent, DagsterEventType, StepSuccessData
    from dagster._core.execution.retries import RetryMode
    from dagster._core.executor.step_delegating.step_delegating_executor import (
        StepDelegatingExecutor,
    )
    from dagster._core.storage.event_log.base import EventLogConnection

    manifest = Path(__file__).resolve().parents[1] / "ingestion/dagster/k8s/dagster.yaml"
    config = next(
        doc
        for doc in yaml.safe_load_all(manifest.read_text())
        if doc and doc.get("metadata", {}).get("name") == "map-dagster-instance-west-v2"
    )
    instance_config = yaml.safe_load(config["data"]["dagster.yaml"])
    values = dict(
        item.split("=", 1) for item in instance_config["run_launcher"]["config"]["env_vars"]
    )
    for key in ("DAGSTER_EXECUTOR_POP_EVENTS_OFFSET", "DAGSTER_EXECUTOR_POP_EVENTS_LIMIT"):
        monkeypatch.delenv(key, raising=False)
        if key in values:
            monkeypatch.setenv(key, values[key])

    @dagster.op
    def extract():
        return 1

    @dagster.job
    def sample():
        extract()

    with dagster.DagsterInstance.ephemeral() as instance:
        run = instance.create_run_for_job(sample)
        for key in ("extract", "other"):
            instance.report_dagster_event(
                DagsterEvent(
                    event_type_value=DagsterEventType.STEP_SUCCESS.value,
                    job_name=sample.name,
                    step_key=key,
                    event_specific_data=StepSuccessData(duration_ms=1.0),
                ),
                run.run_id,
            )
        read = instance.get_records_for_run
        delayed = True

        def read_visible(*args, **kwargs):
            connection = read(*args, **kwargs)
            records = [
                record
                for record in connection.records
                if not delayed or record.event_log_entry.dagster_event.step_key != "extract"
            ]
            return EventLogConnection(
                records=records, cursor=connection.cursor, has_more=connection.has_more
            )

        monkeypatch.setattr(instance, "get_records_for_run", read_visible)
        executor = StepDelegatingExecutor(Mock(), RetryMode.DISABLED)
        seen = set()
        assert [
            event.step_key for event in executor._pop_events(instance, run.run_id, seen)
        ] == ["other"]
        delayed = False
        assert [
            event.step_key for event in executor._pop_events(instance, run.run_id, seen)
        ] == ["extract"]
        assert executor._pop_events(instance, run.run_id, seen) == []
