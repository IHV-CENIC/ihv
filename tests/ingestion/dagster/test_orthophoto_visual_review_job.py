"""Run the Dagster job that records our visual review of published orthophotos."""

from __future__ import annotations

from typing import Any

from dagster import DagsterInstance
from ingestion.dagster.direct_odm import visual_review_job
from ingestion.dagster.direct_odm.run_tags import MANIFEST_RUN_TAG


def _run(monkeypatch, summary: dict[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
    """Run the job with a recorder that returns the given summary, and keep its calls."""

    calls: list[dict[str, Any]] = []

    def record(reviews: list[dict[str, Any]], **options: Any) -> dict[str, Any]:
        """Record the call, and return the summary."""

        calls.append({"reviews": reviews, **options})
        return summary

    monkeypatch.setattr(visual_review_job, "record_from_catalog", record)
    config = {
        "reviewed_by": "ihv",
        "reviews": [
            {"dataset_id": "derived-odm-big", "status": "approved", "exclude_blocks": ["Q"]},
            {"dataset_id": "derived-odm-unknown", "status": "approved"},
        ],
    }
    with DagsterInstance.ephemeral() as instance:
        result = visual_review_job.map_orthophoto_visual_review_job.execute_in_process(
            run_config={"ops": {"record_orthophoto_visual_reviews": {"config": config}}},
            instance=instance,
            raise_on_error=False,
        )
    return result, calls


def test_the_job_records_the_reviews_and_fails_on_a_refusal(monkeypatch) -> None:
    """The recorded maps stay recorded, and the refused one fails the run so we see it."""

    recorded = [{"dataset_id": "derived-odm-big", "status": "approved", "location": "s3://x"}]
    refused = [{"dataset_id": "derived-odm-unknown", "reason": "not a published orthophoto"}]

    result, calls = _run(monkeypatch, {"recorded": recorded, "refused": refused})

    assert not result.success
    failure = result.failure_data_for_node("record_orthophoto_visual_reviews")
    assert "1 of 2 refused" in failure.user_failure_data.description
    assert failure.user_failure_data.metadata["recorded"].data == recorded
    [call] = calls
    assert call["reviewed_by"] == "ihv"
    assert call["dry_run"] is False
    assert call["reviews"][0]["exclude_blocks"] == ["Q"]
    assert MANIFEST_RUN_TAG not in result.dagster_run.tags


def test_the_job_succeeds_when_each_review_is_recorded(monkeypatch) -> None:
    """The op output is the summary of the recorder."""

    summary = {"recorded": [{"dataset_id": "derived-odm-big"}], "refused": []}

    result, _calls = _run(monkeypatch, summary)

    assert result.success
    assert result.output_for_node("record_orthophoto_visual_reviews") == summary
