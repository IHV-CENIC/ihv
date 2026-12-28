"""Run the orthophoto review backfill as a Dagster job, each hour from its schedule."""

from __future__ import annotations

from typing import Any

import pytest

from ingestion.dagster.direct_odm import review_backfill
from ingestion.dagster.jobs import schedules
from tests.support.map_ingestion_dagster_test_support import load_optional_dagster_definitions

from dagster import DagsterInstance, build_schedule_context, materialize

IMAGE = "registry.example.test/ihv-map-dagster@sha256:" + "0" * 64
SUMMARY = {
    "published": 146,
    "clean": 120,
    "flagged": 9,
    "error": 1,
    "unreadable": 0,
    "pending": 15,
    "active": 1,
    "submitted": ["derived-odm-a", "derived-odm-b", "derived-odm-c"],
    "existing": [],
    "refused": [{"dataset_id": "derived-odm-d", "reason": "ApiException 403: denied"}],
}


def _materialize(monkeypatch, config: dict[str, Any] | None = None) -> tuple[Any, list]:
    """Run the asset with a recorded backfill pass, and return the result and the calls."""

    calls: list[dict[str, Any]] = []

    def backfill_pass(**arguments: Any) -> dict[str, Any]:
        """Record the pass arguments and return the summary of a pass."""

        calls.append(arguments)
        return SUMMARY

    monkeypatch.setattr(review_backfill, "_backfill_pass", backfill_pass)
    run_config = review_backfill.orthophoto_review_backfill_run_config(**(config or {}))
    with DagsterInstance.ephemeral() as instance:
        result = materialize(
            [review_backfill.map_orthophoto_review_backfill],
            run_config=run_config,
            instance=instance,
            raise_on_error=False,
        )
    return result, calls


def test_a_run_submits_one_pass_and_reports_its_counts(monkeypatch) -> None:
    """Without config, one pass runs at the default limit of 4, and the counts are metadata."""

    monkeypatch.setenv("MAP_ORTHOPHOTO_REVIEW_IMAGE", IMAGE)

    result, calls = _materialize(monkeypatch)

    assert result.success
    assert calls == [{"image": IMAGE, "limit": 4, "dry_run": False, "retry_errors": False}]
    [materialization] = result.asset_materializations_for_node(
        "map_orthophoto_review_backfill"
    )
    # The IO manager adds the path where it stored the output.
    metadata = {
        name: value.value for name, value in materialization.metadata.items() if name != "path"
    }
    assert metadata == {
        "published": 146,
        "clean": 120,
        "flagged": 9,
        "error": 1,
        "unreadable": 0,
        "pending": 15,
        "active": 1,
        "submitted": ["derived-odm-a", "derived-odm-b", "derived-odm-c"],
        "existing": [],
        "refused": [{"dataset_id": "derived-odm-d", "reason": "ApiException 403: denied"}],
        "dry_run": False,
        "retry_errors": False,
    }


def test_config_sets_the_limit_and_a_dry_run(monkeypatch) -> None:
    """The run config passes its limit and dry run to the pass."""

    monkeypatch.setenv("MAP_ORTHOPHOTO_REVIEW_IMAGE", IMAGE)

    result, calls = _materialize(monkeypatch, {"limit": 2, "dry_run": True})

    assert result.success
    assert calls == [{"image": IMAGE, "limit": 2, "dry_run": True, "retry_errors": False}]


def test_config_retries_the_maps_whose_review_ended_in_error(monkeypatch) -> None:
    """A run with ``retry_errors`` passes it to the pass and reports it as metadata."""

    monkeypatch.setenv("MAP_ORTHOPHOTO_REVIEW_IMAGE", IMAGE)

    result, calls = _materialize(monkeypatch, {"retry_errors": True})

    assert result.success
    assert calls == [{"image": IMAGE, "limit": 4, "dry_run": False, "retry_errors": True}]
    [materialization] = result.asset_materializations_for_node(
        "map_orthophoto_review_backfill"
    )
    assert materialization.metadata["retry_errors"].value is True


@pytest.mark.parametrize("image,config", [("", {}), (" ", {}), (IMAGE, {"limit": 0})])
def test_a_run_without_the_image_or_with_no_limit_fails_before_the_pass(
    monkeypatch, image: str, config: dict[str, Any]
) -> None:
    """A run Pod without the review image, or a limit below 1, fails and submits nothing."""

    monkeypatch.setenv("MAP_ORTHOPHOTO_REVIEW_IMAGE", image)

    result, calls = _materialize(monkeypatch, config)

    assert not result.success
    assert calls == []


@pytest.mark.parametrize("active", [False, True])
def test_the_hourly_schedule_runs_one_pass_unless_one_is_active(
    monkeypatch, tmp_path, active: bool
) -> None:
    """Each tick requests a run with the default config, or skips while a run is active."""

    definitions = load_optional_dagster_definitions()
    schedule = definitions.resolve_schedule_def("map_orthophoto_review_backfill_schedule")
    asked: list[str] = []

    def has_active_run(instance: Any, job_name: str) -> bool:
        """Record the job asked about, and answer."""

        asked.append(job_name)
        return active

    monkeypatch.setattr(schedules, "_job_has_active_run", has_active_run)
    with DagsterInstance.local_temp(str(tmp_path)) as instance:
        result = schedule.evaluate_tick(build_schedule_context(instance=instance))

    assert schedule.cron_schedule == "20 * * * *"
    assert schedule.job_name == "map_orthophoto_review_backfill_job"
    assert asked == ["map_orthophoto_review_backfill_job"]
    if active:
        assert not result.run_requests
        assert "still active" in result.skip_message
    else:
        [request] = result.run_requests
        config = request.run_config["ops"]["map_orthophoto_review_backfill"]["config"]
        assert config == {"limit": 4, "dry_run": False, "retry_errors": False}


def test_the_active_run_guard_asks_for_nonterminal_runs_of_the_job() -> None:
    """The guard counts the queued, starting, and started runs of the named job."""

    class Instance:
        """Record the runs filter and report one run."""

        filters: Any = None

        def get_runs_count(self, filters: Any) -> int:
            """Record the filter."""

            self.filters = filters
            return 1

    instance = Instance()

    assert schedules._job_has_active_run(instance, "map_orthophoto_review_backfill_job")
    assert instance.filters.job_name == "map_orthophoto_review_backfill_job"
    assert set(instance.filters.statuses) == set(schedules._ACTIVE_RUN_STATUSES)
