"""Tests for shared map-ingestion report update helpers."""

from __future__ import annotations

from ingestion.review.report_update_helpers import (
    updated_report_payload,
    updated_review_queue_report_payload,
)


def test_updated_report_payload_merges_sections_without_mutating_input() -> None:
    """Report updates should preserve sections without mutating the source payload."""

    source = {
        "schema_version": 1,
        "source": {"bucket": "ihv-cenic"},
        "summary": {"set_count": 1},
        "sets": [{"set_id": "original"}],
        "review_queue": [{"set_id": "old-review"}],
    }

    updated = updated_report_payload(
        source,
        sets=[{"set_id": "new"}],
        summary_updates={"processed_set_count": 1},
        review_queue=[{"set_id": "new-review"}],
        extra_sections={"derivative_jobs": [{"job_id": "set-a::thumbnail"}]},
    )

    assert source["sets"] == [{"set_id": "original"}]
    assert source["summary"] == {"set_count": 1}
    assert updated["source"] == {"bucket": "ihv-cenic"}
    assert updated["summary"] == {"set_count": 1, "processed_set_count": 1}
    assert updated["sets"] == [{"set_id": "new"}]
    assert updated["review_queue"] == [{"set_id": "new-review"}]
    assert updated["derivative_jobs"] == [{"job_id": "set-a::thumbnail"}]


def test_updated_review_queue_report_payload_refreshes_queue_and_status() -> None:
    """Review-queue report updates should derive queue summaries from replacement sets."""

    updated = updated_review_queue_report_payload(
        {"summary": {"set_count": 2}},
        sets=[
            {
                "set_id": "ready",
                "sorting_candidate": {
                    "block_id": "H4",
                    "capture_date": "2026-03-25",
                    "status": "ready",
                },
                "extracted_metadata": {"sidecar_gps_summary": {"point_count": 3}},
            },
            {
                "set_id": "review",
                "sorting_candidate": {
                    "status": "needs_review",
                    "reasons": ["missing GPS"],
                },
            },
        ],
        summary_updates={"stage": {"processed": 2}},
    )

    assert updated["summary"]["by_sorting_status"] == {"needs_review": 1, "ready": 1}
    assert updated["summary"]["review_queue"]["review_item_count"] == 1
    assert updated["summary"]["stage"] == {"processed": 2}
    assert [item["set_id"] for item in updated["review_queue"]] == ["review"]
