"""Exercise operator-approved metadata recovery through the actual execution transition."""

from copy import deepcopy
from types import SimpleNamespace

from ingestion.odm.direct.prepared_metadata_retry import (
    MetadataRetryApproval,
    queue_prepared_metadata_retry,
)
from ingestion.odm.direct.batch_transitions import advance_execution_state
from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.prepared_metadata_retry_test_support import (
    failed_entry,
    reviewed_processor,
    digest,
    RetryBatchApi,
    prepared_retry as prepared,
    advance_retry as advance,
)


def test_approved_metadata_retry_waits_at_capacity_then_admits_once(tmp_path, monkeypatch):
    """A prepared explicit retry waits without creating work and consumes one freed slot."""
    monkeypatch.setenv("MAP_DIRECT_ODM_MAX_ACTIVE_PROCESSORS", "3")
    entry = failed_entry()
    original = deepcopy(entry)
    token = "node-one"
    expected = reviewed_processor(entry, token)
    api = RetryBatchApi(entry, token)
    api.reserve(3)
    approval = MetadataRetryApproval(
        retry_token=token,
        metadata_job_uid="metadata-uid",
        processor_sha256=digest(expected),
        reason="metadata node failed",
        approved_by="operator",
    )
    queue_prepared_metadata_retry(
        entry, approval, batch_api=api, queued_at="2026-10-31T18:00:00Z"
    )
    assert entry["execution"]["state"] == "odm_metadata_retry_queued"
    assert api.created == []
    assert {k: v for k, v in entry.items() if k != "execution"} == {
        k: v for k, v in original.items() if k != "execution"
    }
    context = SimpleNamespace(batch_api=api, submit=True, report_directory=tmp_path)
    advance_execution_state(entry, entry["execution"], {}, {}, context=context)
    assert api.created == []
    assert entry["execution"]["waiting_for_processor_capacity"] is True
    del api.jobs["busy-0"]
    advance_execution_state(entry, entry["execution"], {}, {}, context=context)
    assert api.created == [expected]
    assert entry["execution"]["state"] == "local_odm_submitted"
    assert entry["execution"]["direct_odm_job_uid"] == "processor-uid"
    assert entry["execution"]["odm_metadata_job_uid"] == "metadata-uid"
    assert (
        entry["execution"]["retry_history"][-1]["previous_job_name"]
        == original["execution"]["odm_metadata_job_name"]
    )
    advance_execution_state(entry, entry["execution"], {}, {}, context=context)
    assert api.created == [expected]


def test_lost_create_response_adopts_exact_job_without_another_creation(tmp_path):
    """A recorded retry survives a lost response and keeps one authoritative processor UID."""
    import pytest

    q = prepared(tmp_path)
    q.api.lose_response = True
    with pytest.raises(TimeoutError):
        advance(q)
    assert len(q.api.created) == 1
    assert q.entry["execution"]["state"] == "odm_metadata_retry_queued"
    advance(q)
    assert len(q.api.created) == 1
    assert q.entry["execution"]["direct_odm_job_uid"] == "processor-uid"
    assert len(q.entry["execution"]["retry_history"]) == 1


def test_interruption_before_outer_checkpoint_adopts_without_duplicate_history(tmp_path):
    """A lost journal checkpoint cannot duplicate a processor or its retry history."""
    q = prepared(tmp_path)
    saved = deepcopy(q.entry)
    advance(q)
    q.entry = saved
    advance(q)
    assert len(q.api.created) == 1
    assert len(q.entry["execution"]["retry_history"]) == 1
    assert q.entry["execution"]["direct_odm_job_uid"] == "processor-uid"


def test_unknown_missing_creation_is_not_replayed(tmp_path):
    """A missing Job after an ambiguous request requires reconciliation rather than replay."""
    import pytest

    q = prepared(tmp_path)
    calls = []

    def lose_before_response(**kwargs):
        calls.append(kwargs)
        raise TimeoutError("request outcome unknown")

    q.api.create_namespaced_job = lose_before_response
    with pytest.raises(TimeoutError):
        advance(q)
    with pytest.raises(ValueError, match="reconciliation"):
        advance(q)
    assert len(calls) == 1
    assert q.entry["execution"]["state"] == "odm_metadata_retry_queued"


def test_changed_orphan_configuration_cannot_be_adopted(tmp_path):
    """A matching name cannot admit a processor whose configuration differs from approval."""
    import pytest

    q = prepared(tmp_path)
    q.api.lose_response = True
    with pytest.raises(TimeoutError):
        advance(q)
    pod_spec_of(q.api.jobs[q.expected["metadata"]["name"]])["hostNetwork"] = True
    with pytest.raises(ValueError, match="configuration differs"):
        advance(q)
    assert len(q.api.created) == 1
    assert q.entry["execution"]["state"] == "odm_metadata_retry_queued"
    assert not q.entry["execution"].get("retry_history")


def test_admitted_processor_uid_change_stops_advancement(tmp_path):
    """The processing state retains its actual UID rather than trusting a reused name."""
    import pytest

    q = prepared(tmp_path)
    advance(q)
    job = q.api.jobs[q.expected["metadata"]["name"]]
    job["metadata"]["uid"] = "replacement-uid"
    job["spec"]["selector"]["matchLabels"]["batch.kubernetes.io/controller-uid"] = (
        "replacement-uid"
    )
    for key in ["batch.kubernetes.io/controller-uid", "controller-uid"]:
        job["spec"]["template"]["metadata"]["labels"][key] = "replacement-uid"
    with pytest.raises(ValueError, match="identity differs"):
        advance(q)
    assert len(q.api.created) == 1
    assert q.entry["execution"]["state"] == "local_odm_submitted"


def test_submit_false_cannot_consume_a_queue_approval(tmp_path):
    """Read-only ticks retain the queued request without a submission intent or Job."""
    q = prepared(tmp_path)
    before = deepcopy(q.entry)
    q.context.submit = False
    advance(q)
    assert q.entry == before
    assert q.api.created == []
    assert not list(tmp_path.rglob("*.json"))


def test_terminating_processor_still_reserves_capacity(tmp_path, monkeypatch):
    """A terminal condition cannot free a slot while its Job still reports terminating Pods."""
    monkeypatch.setenv("MAP_DIRECT_ODM_MAX_ACTIVE_PROCESSORS", "3")
    q = prepared(tmp_path)
    q.api.reserve(3)
    q.api.jobs["busy-0"]["status"] = {
        "terminating": 1,
        "conditions": [{"type": "Complete", "status": "True"}],
    }
    advance(q)
    assert q.api.created == []
    assert q.entry["execution"]["state"] == "odm_metadata_retry_queued"


def test_repeated_identical_queue_request_is_idempotent(tmp_path):
    """A repeated operator request cannot rewrite its approval or create another dry-run."""
    q = prepared(tmp_path)
    saved = deepcopy(q.entry)
    queue_prepared_metadata_retry(q.entry, q.approval, batch_api=q.api)
    assert q.entry == saved
    assert len(q.api.dry_runs) == 1 and not q.api.created


def test_changed_failed_identity_after_queue_is_rejected(tmp_path):
    """Queue admission must retain the original failed identity recorded in the approval."""
    import pytest

    q = prepared(tmp_path)
    q.entry["execution"]["odm_metadata_job_uid"] = "different-failed-uid"
    with pytest.raises(ValueError, match="Failed metadata identity"):
        advance(q)
    assert q.api.created == []


def test_mutating_admission_cannot_change_approved_processor_resources(tmp_path):
    """Server dry-run cannot silently enlarge the explicitly reviewed processor profile."""
    import pytest

    entry = failed_entry()
    expected = reviewed_processor(entry, "node-one")
    api = RetryBatchApi(entry, "node-one")
    original = api.create_namespaced_job

    def mutate(**kwargs):
        body = original(**kwargs)
        pod_spec_of(body)["initContainers"][1]["resources"]["limits"]["memory"] = "999Gi"
        return body

    api.create_namespaced_job = mutate
    approval = MetadataRetryApproval(
        retry_token="node-one",
        metadata_job_uid="metadata-uid",
        processor_sha256=digest(expected),
        reason="node failure",
        approved_by="operator",
    )
    before = deepcopy(entry)
    with pytest.raises(ValueError, match="admission"):
        queue_prepared_metadata_retry(entry, approval, batch_api=api)
    assert entry == before and not api.created


def test_provider_creator_annotation_is_audited_across_operator_and_worker(tmp_path):
    """Creator provenance cannot change the approved executable specification."""
    entry = failed_entry()
    api = RetryBatchApi(entry, "node-one")
    create = api.create_namespaced_job

    def annotate(**kwargs):
        result = create(**kwargs)
        principal = "queue-operator" if kwargs.get("dry_run") else "scheduled-worker"
        result["metadata"]["annotations"] = {"nrp.ai/username": principal}
        if not kwargs.get("dry_run"):
            api.jobs[result["metadata"]["name"]] = deepcopy(result)
        return result

    api.create_namespaced_job = annotate
    approval = MetadataRetryApproval(
        retry_token="node-one",
        metadata_job_uid="metadata-uid",
        processor_sha256=digest(reviewed_processor(entry, "node-one")),
        reason="node failure",
        approved_by="operator",
    )
    queue_prepared_metadata_retry(entry, approval, batch_api=api)
    context = SimpleNamespace(batch_api=api, submit=True, report_directory=tmp_path)
    advance_execution_state(entry, entry["execution"], {}, {}, context=context)
    assert len(api.created) == 1
    assert (
        entry["execution"]["prepared_metadata_retry_result"]["creator"] == "scheduled-worker"
    )


def test_matching_processor_without_approval_submission_intent_is_not_adopted(tmp_path):
    """A matching Job from another path cannot consume an unsubmitted queue approval."""
    import pytest

    q = prepared(tmp_path)
    before = deepcopy(q.entry)
    q.api.create_namespaced_job(namespace="ihv-cenic", body=q.expected)
    with pytest.raises(ValueError, match="submission intent"):
        advance(q)
    assert q.entry == before and len(q.api.created) == 1


def test_changed_submission_intent_cannot_authorize_orphan_adoption(tmp_path):
    """A response loss cannot adopt an existing Job against a changed intent record."""
    import json
    import pytest

    q = prepared(tmp_path)
    q.api.lose_response = True
    with pytest.raises(TimeoutError):
        advance(q)
    intent = next((tmp_path / "metadata-retry-submissions").glob("*.json"))
    record = json.loads(intent.read_text())
    record["approval_sha256"] = "foreign-approval"
    intent.write_text(json.dumps(record))
    before = deepcopy(q.entry)
    with pytest.raises(ValueError, match="submission intent"):
        advance(q)
    assert q.entry == before and len(q.api.created) == 1
