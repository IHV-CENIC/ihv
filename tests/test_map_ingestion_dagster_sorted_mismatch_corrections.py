"""Tests for Dagster sorted-mismatch correction report publication."""

from __future__ import annotations

from typing import Any

from map.ingestion import dagster_sorted_mismatch_corrections as corrections


def test_publish_sorted_mismatch_apply_report_uses_stable_s3_report_root(
    monkeypatch: Any,
) -> None:
    """The completed apply report should be sent to the configured S3 report root."""

    calls: list[tuple[dict[str, str], str]] = []

    def fake_publish(
        artifacts: dict[str, str],
        destination_root: str,
    ) -> dict[str, str]:
        calls.append((artifacts, destination_root))
        return {
            "sorted_mismatch_apply_report": (
                f"{destination_root}/sorted-media-mismatch-apply-report.json"
            )
        }

    monkeypatch.setattr(corrections, "publish_local_artifacts_to_s3", fake_publish)

    published = corrections.publish_sorted_mismatch_apply_report(
        "/var/lib/map-ingestion/reports/sorted-media-mismatch-apply-report.json",
        "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports",
    )

    assert calls == [
        (
            {
                "sorted_mismatch_apply_report": (
                    "/var/lib/map-ingestion/reports/sorted-media-mismatch-apply-report.json"
                )
            },
            "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports",
        )
    ]
    assert published == {
        "sorted_mismatch_apply_report": (
            "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/"
            "sorted-media-mismatch-apply-report.json"
        )
    }
