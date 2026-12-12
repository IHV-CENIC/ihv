"""Recover metadata-stage failures without fabricating a prior processor."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

import ingestion.odm.retry_direct_odm_batch as retry_cli
from ingestion.kubernetes import kubectl_batch_api
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from ingestion.odm.direct_odm_batch_job_support import direct_odm_retry_job_name
from ingestion.odm.direct_odm_batch_retries import retry_failed_direct_odm_entry
from ingestion.odm.direct_odm_preflight_retries import preflight_failed_direct_odm_entry
from ingestion.odm.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    odm_metadata_job_name,
    odm_retry_metadata_job_name,
)
from tests.support.k8s_manifest_support import pod_spec_of


def _failed_metadata_entry(workspace: str) -> dict:
    dataset_id = "native-rgb-metadata-failure"
    return {
        "asset_class": "drone_rgb_image",
        "dataset_id": dataset_id,
        "file_count": 354,
        "processing_file_count": 354,
        "set_prefix": "IHV/SORTED/BLOCKS/B-North/2026-07-03/m3m/DJI_NATIVE",
        "source_image_selection": "m3m_rgb",
        "source_image_scope": "root_native_only",
        "total_size": 3626213376,
        "workspace_mode": workspace,
        "execution": {
            "direct_odm_job_name": None,
            "odm_metadata_job_name": odm_metadata_job_name(dataset_id),
            "odm_metadata_job_namespace": "ihv-cenic",
            "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
            "reason": "odm_metadata_job_failed",
            "state": "failed",
        },
    }


@pytest.mark.parametrize("workspace", ["cephfs", "node_local"])
@pytest.mark.parametrize(
    "failure_reason", ["odm_metadata_job_failed", "odm_metadata_job_missing"]
)
def test_metadata_failure_preflight_and_processor_retry_preserve_original(
    tmp_path: Path, workspace: str, failure_reason: str
) -> None:
    """Metadata recovery preserves source policy and the original failed attempt."""
    entry = _failed_metadata_entry(workspace)
    entry["execution"]["reason"] = failure_reason
    previous = deepcopy(entry["execution"])
    dataset_id = entry["dataset_id"]
    token = "node-failure-one"
    metadata_name = odm_retry_metadata_job_name(dataset_id, token)
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    original_bytes = manifest_path.read_bytes()
    api = BatchApiDouble()
    if failure_reason == "odm_metadata_job_failed":
        api.states[("ihv-cenic", previous["odm_metadata_job_name"])] = "failed"
    kwargs = {
        "approval_manifest_path": manifest_path,
        "report_root": tmp_path,
        "dataset_id": dataset_id,
        "retry_token": token,
        "reason": "metadata Pod evicted before processor admission",
        "batch_api": api,
    }

    preflight = preflight_failed_direct_odm_entry(**kwargs)

    assert preflight["job_name"] == metadata_name
    assert manifest_path.read_bytes() == original_bytes
    assert len(api.created) == 1
    assert api.created[0]["metadata"]["name"] == metadata_name
    assert pod_spec_of(api.created[0])["containers"][0]["name"] == "metadata"
    assert api.deleted == []
    with pytest.raises(ValueError, match="successful orientation metadata Job"):
        retry_failed_direct_odm_entry(**kwargs)
    assert len(api.created) == 1
    assert manifest_path.read_bytes() == original_bytes

    api.states[("ihv-cenic", metadata_name)] = "succeeded"
    result = retry_failed_direct_odm_entry(**kwargs, retried_at="2026-10-15T00:20:00Z")

    after = json.loads(manifest_path.read_text())["candidates"][0]
    execution = after.pop("execution")
    assert after == {key: value for key, value in entry.items() if key != "execution"}
    assert result["state"] == (
        "local_odm_submitted" if workspace == "node_local" else "odm_submitted"
    )
    assert len(api.created) == 2
    assert api.deleted == []
    processor = api.created[1]
    assert execution["direct_odm_job_name"] == processor["metadata"]["name"]
    assert execution["odm_metadata_job_name"] == metadata_name
    assert execution["odm_metadata_retry_token"] == token
    assert execution["odm_metadata_orientation_version"] == ORIENTATION_PREFLIGHT_VERSION
    history = execution["retry_history"][-1]
    assert history["previous_stage"] == "odm_metadata"
    assert history["previous_job_name"] == previous["odm_metadata_job_name"]
    assert history["previous_reason"] == previous["reason"]
    assert history["retry_token"] == token
    assert (
        processor["metadata"]["labels"]["ihv.cenic/retry-of"]
        == (previous["odm_metadata_job_name"][:63])
    )
    pod = pod_spec_of(processor)
    if workspace == "node_local":
        process = next(c for c in pod["initContainers"] if c["name"] == "process")
        assert "/" + metadata_name + "/images.json" in process["args"][0]
        assert "ODM source bytes changed after metadata preflight" in process["args"][0]
    else:
        assert (
            "ODM source bytes changed after metadata preflight"
            in pod["containers"][0]["args"][0]
        )
    audits = list((tmp_path / "direct-odm-batch" / "retry-audits").glob("*.json"))
    assert json.loads(audits[0].read_text())["previous_stage"] == "odm_metadata"


@pytest.mark.parametrize(
    "action", [preflight_failed_direct_odm_entry, retry_failed_direct_odm_entry]
)
@pytest.mark.parametrize(
    "change",
    [
        {"reason": "source_download_failed"},
        {"odm_metadata_job_name": "another-dataset"},
        {"odm_metadata_orientation_version": "old-version"},
        {"odm_metadata_orientation_version": None},
    ],
)
def test_metadata_only_retry_rejects_unproven_origin_before_api(
    tmp_path: Path, action, change: dict
) -> None:
    """Unproven metadata failures leave approval and Kubernetes state untouched."""
    entry = _failed_metadata_entry("node_local")
    entry["execution"].update(change)
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    original = manifest_path.read_bytes()

    class NoApi:
        def __getattr__(self, name):
            raise AssertionError("unproven metadata origin reached Kubernetes: " + name)

    with pytest.raises(ValueError):
        action(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=entry["dataset_id"],
            retry_token="new-token",
            reason="metadata retry",
            batch_api=NoApi(),
        )
    assert manifest_path.read_bytes() == original


@pytest.mark.parametrize(
    "action", [preflight_failed_direct_odm_entry, retry_failed_direct_odm_entry]
)
@pytest.mark.parametrize("original_state", ["running", "succeeded"])
def test_metadata_only_retry_rejects_nonfailed_original(
    tmp_path: Path, action, original_state: str
) -> None:
    """Active or successful metadata Jobs cannot authorize failure recovery."""
    entry = _failed_metadata_entry("node_local")
    api = BatchApiDouble()
    api.states[("ihv-cenic", entry["execution"]["odm_metadata_job_name"])] = original_state
    api.states[("ihv-cenic", odm_retry_metadata_job_name(entry["dataset_id"], "token"))] = (
        "succeeded"
    )
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    original = manifest_path.read_bytes()
    with pytest.raises(ValueError, match="failed or missing metadata Job"):
        action(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=entry["dataset_id"],
            retry_token="token",
            reason="metadata retry",
            batch_api=api,
        )
    assert api.created == api.deleted == []
    assert manifest_path.read_bytes() == original


def test_metadata_failure_requires_matching_successful_preflight_token(tmp_path: Path) -> None:
    """Processor admission requires a successful preflight for the requested token."""
    entry = _failed_metadata_entry("node_local")
    api = BatchApiDouble()
    api.states[("ihv-cenic", entry["execution"]["odm_metadata_job_name"])] = "failed"
    api.states[
        ("ihv-cenic", odm_retry_metadata_job_name(entry["dataset_id"], "old-token"))
    ] = "succeeded"
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    original = manifest_path.read_bytes()
    with pytest.raises(ValueError, match="successful orientation metadata Job"):
        retry_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=entry["dataset_id"],
            retry_token="new-token",
            reason="metadata retry",
            batch_api=api,
        )
    assert api.created == api.deleted == []
    assert manifest_path.read_bytes() == original


def test_processor_after_metadata_recovery_keeps_the_verified_cache_path(
    tmp_path: Path,
) -> None:
    """Later processor retries retain the verified metadata cache identity."""
    entry = _failed_metadata_entry("node_local")
    dataset_id = entry["dataset_id"]
    token = "metadata-recovery"
    metadata_name = odm_retry_metadata_job_name(dataset_id, token)
    execution = entry["execution"]
    execution.update(
        direct_odm_job_name="map-local-odm-failed-after-metadata-recovery",
        odm_metadata_job_name=metadata_name,
        odm_metadata_retry_token=token,
        reason="local_odm_job_failed",
        retry_history=[{"retry_token": token, "previous_stage": "odm_metadata"}],
    )
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    api = BatchApiDouble()
    api.states[("ihv-cenic", metadata_name)] = "succeeded"
    result = retry_failed_direct_odm_entry(
        approval_manifest_path=manifest_path,
        report_root=tmp_path,
        dataset_id=dataset_id,
        retry_token="processor-recovery-two",
        reason="retry processor with retained verified metadata",
        batch_api=api,
    )
    assert result["job_name"] == direct_odm_retry_job_name(
        dataset_id, "processor-recovery-two"
    )
    process = pod_spec_of(api.created[0])["initContainers"][1]
    assert "/" + metadata_name + "/images.json" in process["args"][0]
    assert api.deleted == []


@pytest.mark.parametrize("metadata_token", ["", "  ", 3, "unrelated-token"])
def test_processor_retry_rejects_a_changed_metadata_token_before_api(
    tmp_path: Path, metadata_token
) -> None:
    """A changed metadata token cannot reach Kubernetes or alter approval."""
    entry = _failed_metadata_entry("node_local")
    entry["execution"].update(
        direct_odm_job_name="failed-processor",
        odm_metadata_job_name=odm_retry_metadata_job_name(entry["dataset_id"], "original"),
        odm_metadata_retry_token=metadata_token,
    )
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    original = manifest_path.read_bytes()

    class NoApi:
        def __getattr__(self, name):
            raise AssertionError("changed metadata token reached Kubernetes: " + name)

    with pytest.raises(ValueError, match="metadata retry token|mismatched orientation"):
        retry_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=entry["dataset_id"],
            retry_token="new-processor-token",
            reason="processor retry",
            batch_api=NoApi(),
        )
    assert manifest_path.read_bytes() == original


def test_metadata_recovery_rejects_an_existing_processor(tmp_path: Path) -> None:
    """Metadata recovery preserves an existing processor and all approval bytes."""
    entry = _failed_metadata_entry("node_local")
    dataset_id = entry["dataset_id"]
    token = "node-recovery"
    api = BatchApiDouble()
    api.states[("ihv-cenic", entry["execution"]["odm_metadata_job_name"])] = "failed"
    api.states[("ihv-cenic", odm_retry_metadata_job_name(dataset_id, token))] = "succeeded"
    api.states[("ihv-cenic", direct_odm_retry_job_name(dataset_id, token))] = "running"
    original_states = deepcopy(api.states)
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    original = manifest_path.read_bytes()
    with pytest.raises(ValueError, match="retry Job already exists"):
        retry_failed_direct_odm_entry(
            approval_manifest_path=manifest_path,
            report_root=tmp_path,
            dataset_id=dataset_id,
            retry_token=token,
            reason="metadata recovered",
            batch_api=api,
        )
    assert api.created == api.deleted == []
    assert api.states == original_states
    assert manifest_path.read_bytes() == original


def test_cli_recovers_metadata_failure_with_the_same_two_step_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The operator CLI recovers metadata failures through its existing two steps."""
    entry = _failed_metadata_entry("node_local")
    dataset_id = entry["dataset_id"]
    token = "cli-metadata-recovery"
    api = BatchApiDouble()
    api.states[("ihv-cenic", entry["execution"]["odm_metadata_job_name"])] = "failed"
    monkeypatch.setattr(kubectl_batch_api, "KubectlBatchApi", lambda: api)
    manifest_path = tmp_path / "approval.json"
    manifest_path.write_text(json.dumps({"candidates": [entry]}))
    original = manifest_path.read_bytes()
    common = [
        "--manifest",
        str(manifest_path),
        "--report-root",
        str(tmp_path),
        "--dataset-id",
        dataset_id,
        "--retry-token",
        token,
        "--reason",
        "metadata Pod eviction",
    ]
    assert retry_cli.main([*common, "--preflight-only"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "failed"
    assert manifest_path.read_bytes() == original
    api.states[("ihv-cenic", odm_retry_metadata_job_name(dataset_id, token))] = "succeeded"
    assert retry_cli.main(common) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "local_odm_submitted"
    assert len(api.created) == 2
    assert api.deleted == []
