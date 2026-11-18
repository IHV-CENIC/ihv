"""Keep current Job UIDs tied to actual submissions and retain prior observations."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble, BatchApiError
from ingestion.odm import direct_odm_batch_kubernetes as jobs
from ingestion.odm.direct_odm_batch_retries import retry_failed_direct_odm_entry
from ingestion.odm.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    odm_metadata_job_name,
    odm_retry_metadata_job_name,
)


@pytest.mark.parametrize(
    "stage", ["direct_odm_download", "odm_metadata", "direct_odm", "workspace_upload", "cog"]
)
@pytest.mark.parametrize("change", ["name", "namespace"])
def test_changed_identity_retires_only_its_stage_uid(stage, change) -> None:
    """A changed name or namespace cannot retain a UID observed for another Job."""
    execution = {
        f"{stage}_job_name": "old-job",
        f"{stage}_job_namespace": "ihv-cenic",
        f"{stage}_job_uid": "old-uid",
        "another_stage_job_uid": "untouched",
        "job_identity_history": [{"older": "retained"}],
    }
    body = {"metadata": {"name": "old-job", "namespace": "ihv-cenic"}}
    body["metadata"][change] = "replacement"

    jobs.record_job_identity(execution, body, stage=stage)

    assert f"{stage}_job_uid" not in execution
    assert execution["another_stage_job_uid"] == "untouched"
    assert execution["job_identity_history"] == [
        {"older": "retained"},
        {
            "stage": stage,
            "job_name": "old-job",
            "job_namespace": "ihv-cenic",
            "job_uid": "old-uid",
        },
    ]


@pytest.mark.parametrize("stage", ["odm_metadata", "direct_odm", "cog"])
@pytest.mark.parametrize("explicit_namespace", [True, False])
def test_cached_identity_keeps_uid_without_resubmission(stage, explicit_namespace) -> None:
    """Adopting an unchanged cached identity preserves its existing UID observation."""
    execution = {f"{stage}_job_name": "cached", f"{stage}_job_uid": "cached-uid"}
    if explicit_namespace:
        execution[f"{stage}_job_namespace"] = "ihv-cenic"
    body = {"metadata": {"name": "cached", "namespace": "ihv-cenic"}}

    jobs.record_job_identity(execution, body, stage=stage)

    assert execution[f"{stage}_job_uid"] == "cached-uid"
    assert "job_identity_history" not in execution


@pytest.mark.parametrize(
    "response",
    [
        None,
        {"metadata": {"uid": "new-uid"}},
        SimpleNamespace(metadata=SimpleNamespace(uid="new-uid")),
    ],
)
@pytest.mark.parametrize("conflict", [False, True])
def test_submission_uses_only_api_uid_and_archives_prior_same_name(response, conflict) -> None:
    """Recreated names and unknown conflict responses cannot certify the prior UID."""
    execution = {
        "cog_job_name": "same-name",
        "cog_job_namespace": "ihv-cenic",
        "cog_job_uid": "old-uid",
    }
    body = {"metadata": {"name": "same-name", "namespace": "ihv-cenic", "uid": "untrusted"}}

    class Api:
        def create_namespaced_job(self, **kwargs):
            assert kwargs == {"namespace": "ihv-cenic", "body": body}
            if conflict:
                raise BatchApiError(409)
            return response

    identity = jobs.submit_job(Api(), body, execution, stage="cog")

    assert identity == jobs.DirectOdmJobIdentity("same-name", "ihv-cenic")
    assert execution.get("cog_job_uid") == (
        "new-uid" if response is not None and not conflict else None
    )
    assert execution["job_identity_history"] == [
        {
            "stage": "cog",
            "job_name": "same-name",
            "job_namespace": "ihv-cenic",
            "job_uid": "old-uid",
        }
    ]


@pytest.mark.parametrize("uid", [None, "", " padded ", 7])
def test_unusable_api_uid_remains_unknown(uid) -> None:
    """An unusable optional response UID never becomes a current identity claim."""

    class Api:
        def create_namespaced_job(self, **_kwargs):
            return {"metadata": {"uid": uid}}

    execution = {}
    jobs.submit_job(
        Api(),
        {"metadata": {"name": "new", "namespace": "ihv-cenic"}},
        execution,
        stage="direct_odm",
    )
    assert execution == {"direct_odm_job_name": "new", "direct_odm_job_namespace": "ihv-cenic"}


def test_failed_submission_preserves_identity_and_audit() -> None:
    """A refused creation must not retire the current UID or alter any prior audit."""
    execution = {"direct_odm_job_name": "old", "direct_odm_job_uid": "uid"}
    before = deepcopy(execution)

    class Api:
        def create_namespaced_job(self, **_kwargs):
            raise BatchApiError(403)

    with pytest.raises(BatchApiError):
        jobs.submit_job(
            Api(),
            {"metadata": {"name": "new", "namespace": "ihv-cenic"}},
            execution,
            stage="direct_odm",
        )
    assert execution == before


@pytest.mark.parametrize("failed_stage", ["direct_odm", "odm_metadata"])
@pytest.mark.parametrize("workspace", ["node_local", "cephfs"])
def test_public_retry_keeps_source_cache_and_historical_uids(
    tmp_path: Path, failed_stage: str, workspace: str
) -> None:
    """Public retries retain source policy, verified caches, and prior UID observations."""
    dataset_id = "uid-regression"
    token = "processor-next"
    original_metadata = odm_metadata_job_name(dataset_id)
    cached_metadata = odm_retry_metadata_job_name(dataset_id, "verified-cache")
    execution = {
        "state": "failed",
        "reason": "local_odm_job_failed"
        if failed_stage == "direct_odm"
        else "odm_metadata_job_failed",
        "odm_metadata_job_name": cached_metadata
        if failed_stage == "direct_odm"
        else original_metadata,
        "odm_metadata_job_namespace": "ihv-cenic",
        "odm_metadata_job_uid": "metadata-uid",
        "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
        "retry_history": [{"retry_token": "older"}],
    }
    if failed_stage == "direct_odm":
        execution.update(
            direct_odm_job_name="old-processor",
            direct_odm_job_namespace="ihv-cenic",
            direct_odm_job_uid="processor-uid",
            odm_metadata_retry_token="verified-cache",
        )
    entry = {
        "asset_class": "drone_rgb_image",
        "dataset_id": dataset_id,
        "set_prefix": "IHV/SORTED/BLOCKS/B-North/2026-07-03/m3m/DJI_NATIVE",
        "file_count": 354,
        "processing_file_count": 354,
        "total_size": 3626213376,
        "source_image_scope": "root_native_only",
        "source_image_selection": "m3m_rgb",
        "workspace_mode": workspace,
        "approval": {"status": "approved"},
        "execution": execution,
    }
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    api = BatchApiDouble()
    api.states[("ihv-cenic", original_metadata)] = "failed"
    verified_name = (
        cached_metadata
        if failed_stage == "direct_odm"
        else odm_retry_metadata_job_name(dataset_id, token)
    )
    api.states[("ihv-cenic", verified_name)] = "succeeded"

    retry_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token=token,
        reason="replace failed Job with retained source evidence",
        batch_api=api,
    )

    after = json.loads(manifest_path.read_text())["candidates"][0]
    current = after.pop("execution")
    assert after == {k: v for k, v in entry.items() if k != "execution"}
    assert "direct_odm_job_uid" not in current
    assert current["odm_metadata_job_name"] == verified_name
    assert current["retry_history"][0] == {"retry_token": "older"}
    assert api.deleted == []
    history = current["job_identity_history"]
    if failed_stage == "direct_odm":
        assert current["odm_metadata_job_uid"] == "metadata-uid"
        assert history == [
            {
                "stage": "direct_odm",
                "job_name": "old-processor",
                "job_namespace": "ihv-cenic",
                "job_uid": "processor-uid",
            }
        ]
    else:
        assert "odm_metadata_job_uid" not in current
        assert history == [
            {
                "stage": "odm_metadata",
                "job_name": original_metadata,
                "job_namespace": "ihv-cenic",
                "job_uid": "metadata-uid",
            }
        ]
