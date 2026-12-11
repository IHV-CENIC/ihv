"""Protect local ODM transition and retry workspace identities."""

from types import SimpleNamespace

import pytest

from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from ingestion.odm.direct_odm_batch_job_support import DIRECT_ODM_SCRATCH_CLAIM
from ingestion.odm.direct_odm_local_job import (
    local_retry_metadata_dir,
)
from ingestion.odm.direct_odm_batch_transitions import advance_execution_state
from tests.support.direct_odm_job_test_support import local_rgb_entry
from tests.support.k8s_manifest_support import pod_spec_of


@pytest.mark.parametrize(
    "state,expected",
    [
        ("running", "local_odm_submitted"),
        ("succeeded", "workspace_upload_submitted"),
        ("failed", "failed"),
        (None, "failed"),
    ],
)
def test_local_transition_requires_verified_job_success(state, expected):
    """A local processor alone cannot release publication."""
    api = BatchApiDouble()
    api.states[("ihv-cenic", "local-test")] = state
    execution = {"state": "local_odm_submitted", "direct_odm_job_name": "local-test"}
    advance_execution_state(
        local_rgb_entry(), execution, {}, {}, context=SimpleNamespace(batch_api=api)
    )
    assert execution["state"] == expected
    assert not api.created
    if state == "succeeded":
        assert execution["workspace_upload_job_name"] == "local-test"


@pytest.mark.parametrize("workspace_gib", [None, 656])
def test_local_retry_redownloads_without_a_ceph_workspace(tmp_path, workspace_gib):
    """A failed local Job receives a distinct local retry and checkpoint identity."""
    import json
    from ingestion.odm.direct_odm_batch_retries import retry_failed_direct_odm_entry
    from ingestion.odm.direct_odm_metadata_job import (
        ORIENTATION_PREFLIGHT_VERSION,
        odm_metadata_job_name,
    )

    candidate = {
        **local_rgb_entry(),
        "workspace_mode": "node_local",
        "execution": {
            "state": "failed",
            "direct_odm_job_name": "old-local",
            "odm_metadata_job_name": odm_metadata_job_name(local_rgb_entry()["dataset_id"]),
            "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
            "reason": "local_odm_job_failed",
        },
    }
    if workspace_gib is not None:
        candidate["local_workspace_gib"] = workspace_gib
    manifest = tmp_path / "approval.json"
    manifest.write_text(json.dumps({"candidates": [candidate]}))
    api = BatchApiDouble()
    api.states[("ihv-cenic", odm_metadata_job_name(candidate["dataset_id"]))] = "succeeded"
    result = retry_failed_direct_odm_entry(
        approval_manifest_path=manifest,
        report_root=tmp_path,
        dataset_id=candidate["dataset_id"],
        retry_token="retry1",
        reason="retry local source",
        batch_api=api,
    )
    assert result["state"] == "local_odm_submitted"
    pod = pod_spec_of(api.created[0])
    assert "emptyDir" in pod["volumes"][0]
    assert pod["volumes"][0]["emptyDir"]["sizeLimit"] == f"{workspace_gib or 80}Gi"
    for container in [*pod["initContainers"], *pod["containers"]]:
        assert container["resources"]["requests"]["ephemeral-storage"] == (
            f"{workspace_gib or 80}Gi"
        )
    assert result["job_name"] in pod["containers"][0]["args"][0]
    assert api.created[0]["metadata"]["labels"]["ihv.cenic/retry-of"] == "old-local"
    history = json.loads(manifest.read_text())["candidates"][0]["execution"]["retry_history"]
    assert history[-1]["reused_cephfs_workspace"] is False


def test_legacy_local_retry_reads_only_its_token_preflight(tmp_path):
    """A prior generic metadata cache cannot satisfy a legacy local retry."""

    import json
    from ingestion.odm.direct_odm_batch_retries import retry_failed_direct_odm_entry
    from ingestion.odm.direct_odm_metadata_job import odm_retry_metadata_job_name

    candidate = {
        **local_rgb_entry(),
        "workspace_mode": "node_local",
        "execution": {"state": "failed", "direct_odm_job_name": "old-local"},
    }
    manifest = tmp_path / "approval.json"
    manifest.write_text(json.dumps({"candidates": [candidate]}))
    metadata_name = odm_retry_metadata_job_name(candidate["dataset_id"], "review-one")
    api = BatchApiDouble()
    api.states[("ihv-cenic", metadata_name)] = "succeeded"

    retry_failed_direct_odm_entry(
        approval_manifest_path=manifest,
        report_root=tmp_path,
        dataset_id=candidate["dataset_id"],
        retry_token="review-one",
        reason="fresh orientation review passed",
        batch_api=api,
    )

    pod = pod_spec_of(api.created[0])
    download, process = pod["initContainers"]
    assert "python3" not in download["args"][0]
    assert not any(mount["name"] == "metadata" for mount in download["volumeMounts"])
    assert (
        local_retry_metadata_dir(candidate["dataset_id"], metadata_name)
        in (process["args"][0])
    )
    assert "odm-metadata-source-sha256.json" in process["args"][0]
    assert {"name": "diagnostics", "mountPath": "/odm-metadata", "readOnly": True} in process[
        "volumeMounts"
    ]
    assert {"name": "diagnostics", "mountPath": "/odm-diagnostics"} in process["volumeMounts"]
    assert next(volume for volume in pod["volumes"] if volume["name"] == "diagnostics") == {
        "name": "diagnostics",
        "persistentVolumeClaim": {"claimName": DIRECT_ODM_SCRATCH_CLAIM},
    }
