"""Private local ODM diagnostics and unchanged approval state."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from ingestion.odm.direct_odm_batch_diagnostics import diagnose_failed_local_odm_entry
from ingestion.odm.direct_odm_metadata_job import odm_retry_metadata_job_name
from tests.support.k8s_manifest_support import pod_spec_of


def test_private_local_diagnostic_keeps_approval_failed(tmp_path: Path) -> None:
    """A diagnosis needs its matching preflight and cannot publish or advance approval."""

    dataset_id = "drone-multispectral-20260724-dji-202607241118-012"
    token = "cacc-diagnostic-20260927"
    manifest_path = tmp_path / "approval.json"
    manifest = {
        "candidates": [
            {
                "asset_class": "drone_multispectral",
                "dataset_id": dataset_id,
                "file_count": 2400,
                "total_size": 23800049664,
                "set_prefix": "IHV/SORTED/UGCS/Ca-Cc/2026-07-24/m3m/DJI_202607241118_012",
                "source_image_selection": "m3m_four_band",
                "source_image_scope": "root_native_only",
                "processing_file_count": 1920,
                "workspace_mode": "node_local",
                "execution": {"state": "failed", "direct_odm_job_name": "old-local"},
            }
        ]
    }
    original = json.dumps(manifest)
    manifest_path.write_text(original)
    api = BatchApiDouble()
    api.states[("ihv-cenic", "old-local")] = "failed"
    metadata_name = odm_retry_metadata_job_name(dataset_id, token)

    with pytest.raises(ValueError, match="matching successful metadata preflight"):
        diagnose_failed_local_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=dataset_id,
            retry_token=token,
            reason="investigate lost processor",
            batch_api=api,
        )
    assert api.created == []

    api.states[("ihv-cenic", metadata_name)] = "succeeded"
    result = diagnose_failed_local_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token=token,
        reason="investigate lost processor",
        batch_api=api,
        submitted_at="2026-09-28T03:15:00Z",
    )

    assert manifest_path.read_text() == original
    assert len(api.created) == 1
    job = api.created[0]
    assert result["job_name"] == job["metadata"]["name"]
    assert result["output_uri"].startswith("s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/")
    download = pod_spec_of(job)["initContainers"][0]["args"][0]
    assert "*_MS_*.tif" in download and "-eq 1920" in download
    assert pod_spec_of(job)["containers"][0]["args"][0].find("IHV/PUBLISHED/") == -1
    audit = next((tmp_path / "direct-odm-batch/diagnostic-audits").glob("*.json"))
    report = json.loads(audit.read_text())
    assert report["status"] == "submitted"
    assert report["metadata_job_name"] == metadata_name
    assert report["output_uri"] == result["output_uri"]
    assert report["source_image_selection"] == "m3m_four_band"
    assert report["processing_file_count"] == 1920
