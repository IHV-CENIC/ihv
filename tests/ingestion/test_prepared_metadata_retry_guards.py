"""Keep prepared retries bound to metadata, approved inputs and exact native Jobs."""

from copy import deepcopy
from types import SimpleNamespace
import json

import pytest

from ingestion.odm.prepared_metadata_retry import (
    MetadataRetryApproval,
    queue_prepared_metadata_retry,
)
from tests.support.prepared_metadata_retry_test_support import (
    RetryBatchApi,
    failed_entry,
    reviewed_processor,
    digest,
    prepared_retry,
    advance_retry,
)


@pytest.mark.parametrize("change", ["uid", "active", "missing", "namespace"])
def test_metadata_observation_must_match_operator_approval(tmp_path, change):
    """An unproven metadata result cannot approve or create a replacement processor."""
    entry = failed_entry()
    api = RetryBatchApi(entry, "node-one")
    name = next(n for n in api.jobs if n != entry["execution"]["odm_metadata_job_name"])
    if change == "uid":
        api.jobs[name]["metadata"]["uid"] = "other-uid"
    elif change == "namespace":
        api.jobs[name]["metadata"]["namespace"] = "another-namespace"
    elif change == "active":
        api.jobs[name]["status"] = {"active": 1}
    else:
        del api.jobs[name]
    approval = MetadataRetryApproval(
        retry_token="node-one",
        metadata_job_uid="metadata-uid",
        processor_sha256=digest(reviewed_processor(entry, "node-one")),
        reason="node failure",
        approved_by="operator",
    )
    before = deepcopy(entry)
    with pytest.raises(ValueError):
        queue_prepared_metadata_retry(entry, approval, batch_api=api)
    assert entry == before and not api.created and not api.dry_runs


@pytest.mark.parametrize(
    "change", ["reason", "processor", "orientation", "namespace", "used_token"]
)
def test_only_explicit_metadata_failures_can_enter_the_queue(tmp_path, change):
    """Processor quality holds and unproven origins cannot use metadata recovery."""
    entry = failed_entry()
    if change == "reason":
        entry["execution"]["reason"] = "local_odm_job_failed"
    elif change == "processor":
        entry["execution"]["direct_odm_job_name"] = "failed-quality-processor"
    elif change == "orientation":
        entry["execution"]["odm_metadata_orientation_version"] = "older-version"
    elif change == "namespace":
        entry["execution"]["odm_metadata_job_namespace"] = "another-namespace"
    else:
        entry["execution"]["retry_history"] = [{"retry_token": "node-one"}]
    api = RetryBatchApi(entry, "node-one")
    approval = MetadataRetryApproval(
        retry_token="node-one",
        metadata_job_uid="metadata-uid",
        processor_sha256=digest(reviewed_processor(entry, "node-one")),
        reason="node failure",
        approved_by="operator",
    )
    before = deepcopy(entry)
    with pytest.raises(ValueError):
        queue_prepared_metadata_retry(entry, approval, batch_api=api)
    assert entry == before and not api.created and not api.dry_runs


@pytest.mark.parametrize(
    "change", ["input", "request", "metadata_uid", "original_uid", "history"]
)
def test_queued_request_rejects_drift_before_processor_creation(tmp_path, change):
    """Source, approval and identity drift retain the queue without new expensive work."""
    q = prepared_retry(tmp_path)
    if change == "input":
        q.entry["set_prefix"] += "changed/"
    elif change == "request":
        q.entry["execution"]["prepared_metadata_retry_request"]["approval"]["reason"] = (
            "changed"
        )
    elif change == "metadata_uid":
        name = next(
            n for n in q.api.jobs if n != q.entry["execution"]["odm_metadata_job_name"]
        )
        q.api.jobs[name]["metadata"]["uid"] = "changed"
    elif change == "original_uid":
        q.entry["execution"]["odm_metadata_job_uid"] = "changed"
    else:
        q.entry["execution"]["retry_history"] = [{"retry_token": "unapproved"}]
    with pytest.raises(ValueError):
        advance_retry(q)
    assert q.api.created == []
    assert q.entry["execution"]["state"] == "odm_metadata_retry_queued"


@pytest.mark.parametrize("mutation", ["host", "container", "environment", "annotation"])
def test_admission_rejects_unrequested_privilege_or_work(tmp_path, mutation):
    """Server defaults cannot authorize host access, extra containers or unknown metadata."""
    entry = failed_entry()
    api = RetryBatchApi(entry, "node-one")
    original = api.create_namespaced_job

    def mutate(**kwargs):
        body = original(**kwargs)
        if mutation == "host":
            body["spec"]["template"]["spec"]["hostNetwork"] = True
        elif mutation == "container":
            body["spec"]["template"]["spec"]["containers"].append(
                {"name": "extra", "image": "foreign"}
            )
        elif mutation == "environment":
            body["spec"]["template"]["spec"]["initContainers"][1].setdefault("env", []).append(
                {"name": "NVIDIA_VISIBLE_DEVICES", "value": "void"}
            )
        else:
            body["metadata"]["annotations"] = {"unknown/control": "unapproved"}
        return body

    api.create_namespaced_job = mutate
    approval = MetadataRetryApproval(
        retry_token="node-one",
        metadata_job_uid="metadata-uid",
        processor_sha256=digest(reviewed_processor(entry, "node-one")),
        reason="node failure",
        approved_by="operator",
    )
    with pytest.raises(ValueError, match="admission"):
        queue_prepared_metadata_retry(entry, approval, batch_api=api)
    assert not api.created and entry["execution"]["state"] == "failed"


def test_sdk_job_observations_use_the_same_guard_as_json(tmp_path):
    """Native V1Job serialization cannot drop UID or specification checks."""
    from kubernetes import client

    codec = client.ApiClient()

    class SdkApi(RetryBatchApi):
        def read_namespaced_job(self, **kwargs):
            result = super().read_namespaced_job(**kwargs)
            return codec.deserialize(json.dumps(result), "V1Job", "application/json")

        def create_namespaced_job(self, **kwargs):
            result = super().create_namespaced_job(**kwargs)
            return codec.deserialize(json.dumps(result), "V1Job", "application/json")

    q = prepared_retry(tmp_path, api_type=SdkApi)
    advance_retry(q)
    assert len(q.api.created) == 1
    assert q.entry["execution"]["direct_odm_job_uid"] == "processor-uid"


def test_an_existing_processor_cannot_be_retroactively_approved(tmp_path):
    """A new queue approval cannot adopt a Job that already predates that approval."""
    entry = failed_entry()
    api = RetryBatchApi(entry, "node-one")
    expected = reviewed_processor(entry, "node-one")
    api.create_namespaced_job(namespace="ihv-cenic", body=expected)
    approval = MetadataRetryApproval(
        retry_token="node-one",
        metadata_job_uid="metadata-uid",
        processor_sha256=digest(expected),
        reason="node failure",
        approved_by="operator",
    )
    with pytest.raises(ValueError, match="already exists"):
        queue_prepared_metadata_retry(entry, approval, batch_api=api)
    assert len(api.created) == 1 and not api.dry_runs


def test_existing_planning_hold_stops_the_new_queued_state(tmp_path, monkeypatch):
    """Queued recovery still passes the existing source and quality planning gate."""
    import ingestion.odm.direct_odm_batch_entry as owner

    q = prepared_retry(tmp_path)
    q.entry["relative_set_path"] = "held-source"
    monkeypatch.setattr(owner, "_build_plan", lambda *_a, **_k: {"orthomosaic_products": []})
    context = SimpleNamespace(metadata={}, report_directory=tmp_path, batch_api=q.api)
    result = owner.advance_direct_odm_batch_entry(q.entry, context=context)
    assert result["state"] == "failed"
    assert q.entry["execution"]["reason"] == "batch_entry_not_plannable"
    assert not q.api.created


@pytest.mark.parametrize(
    "field",
    [
        "direct_odm_job_namespace",
        "direct_odm_job_uid",
        "odm_metadata_job_namespace",
        "odm_metadata_job_uid",
        "odm_metadata_orientation_version",
        "odm_metadata_retry_token",
    ],
)
def test_admitted_retry_keeps_its_recorded_provenance(tmp_path, field):
    """Later processing cannot silently accept changed approval or stage identities."""
    q = prepared_retry(tmp_path)
    advance_retry(q)
    q.entry["execution"][field] = "changed"
    with pytest.raises(ValueError, match="provenance"):
        advance_retry(q)
    assert len(q.api.created) == 1
