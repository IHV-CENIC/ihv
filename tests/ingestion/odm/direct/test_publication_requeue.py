"""Send entries that the coverage review failed back to registration, with no new ODM run."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ingestion.odm.direct.publication_requeue import requeue_publications

H5 = "drone-multispectral-20251216-h5-dji-202512161645-010-pose-1224b"
CD = "drone-multispectral-20251217-cd-dji-202512171409-015-pose-1224b"
GEOMETRY = "drone-multispectral-20251217-cd-dji-202512171148-011-pose-1224b"
PASSED = "drone-multispectral-20251216-h4-dji-202512161357-008-pose-1224b"
PROCESSING = "drone-multispectral-20251217-cd-dji-202512171218-012-pose-1224b"
AT = "2026-12-24T15:00:00+00:00"


def _entry(
    tmp_path: Path,
    dataset_id: str,
    *,
    state: str = "failed",
    reason: str | None = "cog_boundary_coverage_incomplete",
    review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a rerun entry, with a coverage review report when ``review`` is given."""

    execution: dict[str, Any] = {
        "state": state,
        "report_paths": {"plan": str(tmp_path / f"{dataset_id}-plan.json")},
        "cog_job_name": f"map-odm-cog-{dataset_id[:20]}",
    }
    if reason:
        execution["reason"] = reason
    if review is not None:
        path = tmp_path / "direct-odm-batch" / f"{dataset_id}-cog-coverage-review.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(review))
        execution["report_paths"]["cog_coverage_review"] = str(path)
    return {"dataset_id": dataset_id, "run_token": "pose-1224b", "execution": execution}


def _manifest(tmp_path: Path) -> Path:
    """Write a manifest with the two failed partial reruns and three other entries."""

    failed = {"status": "failed", "reason": "cog_boundary_coverage_incomplete"}
    entries = [
        _entry(tmp_path, H5, review=failed),
        _entry(tmp_path, CD, review=failed),
        _entry(tmp_path, GEOMETRY, reason="odm_geometry_review_failed"),
        _entry(
            tmp_path,
            PASSED,
            reason="derived_stac_registration_failed",
            review={"status": "passed"},
        ),
        _entry(tmp_path, PROCESSING, state="odm_submitted", reason=None),
    ]
    path = tmp_path / "direct-odm-batch-approval.json"
    path.write_text(json.dumps({"candidates": entries}))
    return path


def _entries(path: Path) -> dict[str, dict[str, Any]]:
    """Read the manifest entries by dataset ID."""

    return {item["dataset_id"]: item for item in json.loads(path.read_text())["candidates"]}


def test_each_entry_that_the_coverage_review_failed_goes_back_to_registration(
    tmp_path: Path,
) -> None:
    """H5 ``_010`` and Cd ``_015`` wait for the next tick, and the other entries stay."""

    manifest = _manifest(tmp_path)
    before = _entries(manifest)

    summary = requeue_publications(
        [H5, CD, GEOMETRY, PASSED, PROCESSING, "missing"],
        approval_manifest_path=manifest,
        report_root=tmp_path,
        approved_by="josephording",
        reason="the coverage review now holds a rerun to the map it replaces",
        active_runs=list,
        requeued_at=AT,
    )

    assert [item["dataset_id"] for item in summary["requeued"]] == [H5, CD]
    assert [item["dataset_id"] for item in summary["refused"]] == [
        GEOMETRY,
        PASSED,
        PROCESSING,
        "missing",
    ]
    reasons = [item["reason"] for item in summary["refused"]]
    assert "has no coverage review" in reasons[0]
    assert "did not fail the entry" in reasons[1]
    assert "has not failed" in reasons[2]
    assert "exactly one matching entry" in reasons[3]
    entries = _entries(manifest)
    for dataset_id in (H5, CD):
        execution = entries[dataset_id]["execution"]
        assert execution["state"] == "awaiting_public_cog"
        assert "reason" not in execution
        assert execution["cog_job_name"] == before[dataset_id]["execution"]["cog_job_name"]
        (record,) = execution["publication_requeues"]
        assert record["previous_reason"] == "cog_boundary_coverage_incomplete"
        assert (record["approved_by"], record["at"]) == ("josephording", AT)
        audit = json.loads(Path(record["audit"]).read_text())
        assert audit["operation"] == "direct_odm_publication_requeued"
        assert audit["dataset_id"] == dataset_id
        assert Path(record["audit"]).parent.name == "publication-requeue-audits"
    for dataset_id in (GEOMETRY, PASSED, PROCESSING):
        assert entries[dataset_id] == before[dataset_id]


def test_a_requeue_waits_for_a_started_manifest_run(tmp_path: Path) -> None:
    """Another manifest run refuses the whole requeue before the manifest is read."""

    manifest = _manifest(tmp_path)
    before = manifest.read_text()

    with pytest.raises(ValueError, match="batch-run"):
        requeue_publications(
            [H5],
            approval_manifest_path=manifest,
            report_root=tmp_path,
            approved_by="josephording",
            reason="retry",
            active_runs=lambda: ["batch-run"],
        )

    assert manifest.read_text() == before


@pytest.mark.parametrize(("approved_by", "reason"), [("", "retry"), ("josephording", " ")])
def test_a_requeue_needs_an_approver_and_a_reason(
    tmp_path: Path, approved_by: str, reason: str
) -> None:
    """An empty approver or reason changes nothing."""

    manifest = _manifest(tmp_path)
    before = manifest.read_text()

    with pytest.raises(ValueError, match="approver and a reason"):
        requeue_publications(
            [H5],
            approval_manifest_path=manifest,
            report_root=tmp_path,
            approved_by=approved_by,
            reason=reason,
            active_runs=list,
        )

    assert manifest.read_text() == before


def test_nothing_is_written_when_each_entry_is_refused(tmp_path: Path) -> None:
    """A run that requeues no entry leaves the manifest and the audits as they were."""

    manifest = _manifest(tmp_path)
    before = manifest.read_text()

    summary = requeue_publications(
        [GEOMETRY],
        approval_manifest_path=manifest,
        report_root=tmp_path,
        approved_by="josephording",
        reason="retry",
        active_runs=list,
    )

    assert summary["requeued"] == []
    assert manifest.read_text() == before
    assert not (tmp_path / "direct-odm-batch" / "publication-requeue-audits").exists()
