"""Prove that explicit metadata recovery shares real survey admission capacity."""

import json
from types import SimpleNamespace

import ingestion.odm.survey.area_pipeline as pipeline
import ingestion.odm.survey.source_collection as collection
from ingestion.odm.direct.batch_entry import DirectOdmBatchEntryContext
from ingestion.odm.direct.batch_transitions import advance_execution_state
from ingestion.odm.direct.prepared_metadata_retry import (
    MetadataRetryApproval,
    queue_prepared_metadata_retry,
)
from tests.support.prepared_metadata_retry_test_support import (
    failed_entry,
    reviewed_processor,
    digest,
    RetryBatchApi,
)


def test_approved_metadata_retry_gets_one_slot_before_ordinary_work(tmp_path, monkeypatch):
    """The scheduled survey tick admits an approved retry before an ordinary ready entry."""
    monkeypatch.setenv("MAP_DIRECT_ODM_MAX_ACTIVE_PROCESSORS", "3")
    retry = failed_entry("z-retry")
    ordinary = failed_entry("a-ordinary")
    ordinary["execution"]["state"] = "odm_metadata_submitted"
    expected = reviewed_processor(retry, "node-one")
    api = RetryBatchApi(retry, "node-one")
    api.reserve(2)
    name = ordinary["execution"]["odm_metadata_job_name"]
    api.jobs[name] = {
        "metadata": {"name": name, "namespace": "ihv-cenic", "uid": "ordinary-meta-uid"},
        "status": {"succeeded": 1},
    }
    queue_prepared_metadata_retry(
        retry,
        MetadataRetryApproval(
            retry_token="node-one",
            metadata_job_uid="metadata-uid",
            processor_sha256=digest(expected),
            reason="node failure",
            approved_by="operator",
        ),
        batch_api=api,
    )
    (tmp_path / "survey-area-policy.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "enabled": True,
                "bucket": "ihv-cenic",
                "approved_by": "operator",
                "processing_revision": "v1",
                "seed_prefixes": [],
            }
        )
    )
    root = tmp_path / "survey-areas"
    root.mkdir()
    products = {}
    inputs = {}
    for letter, entry in [("a", ordinary), ("z", retry)]:
        version = letter * 64
        inputs[version] = {k: v for k, v in entry.items() if k != "execution"}
        path = root / (version + ".json")
        path.write_text(
            json.dumps(
                {"version": version, "entry": inputs[version], "metadata": {}, "plan": {}}
            )
        )
        products[version] = {
            "state": entry["execution"]["state"],
            "entry": entry,
            "admission": str(path),
            "admission_sha256": pipeline.sha256(path.read_bytes()).hexdigest(),
        }
    holds = [{"capture_date": "2026-06-22", "area_name": "Big 2"}]
    (root / "state.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "products": products,
                "operator_holds": holds,
                "discovery": {"held": [], "boundary_revision": "d" * 64},
                "admission_errors": [],
            }
        )
    )
    store = SimpleNamespace(
        dataset_queries=SimpleNamespace(list=lambda: []), close=lambda: None
    )
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: (object(), store, []))
    monkeypatch.setattr(collection, "collect_survey_sources", lambda *_: [])
    monkeypatch.setattr(
        pipeline,
        "_discover",
        lambda *_: {"candidates": [], "held": [], "boundary_revision": "d" * 64},
    )
    order = []

    def advance(entry, *, context):
        order.append(entry["dataset_id"])
        return advance_execution_state(entry, entry["execution"], {}, {}, context=context)

    monkeypatch.setattr(pipeline, "advance_direct_odm_batch_entry", advance)
    context = DirectOdmBatchEntryContext(
        metadata={},
        report_directory=tmp_path,
        batch_id="survey-test",
        submit=True,
        store_kind="local",
        store_root=tmp_path / "catalog",
        titiler_url="http://unused.invalid",
        batch_api=api,
    )
    pipeline.advance_survey_areas(context)
    after = json.loads((root / "state.json").read_text())
    assert order == ["z-retry", "a-ordinary"]
    assert api.created == [expected]
    assert after["products"]["z" * 64]["state"] == "local_odm_submitted"
    assert after["products"]["a" * 64]["entry"]["execution"]["waiting_for_processor_capacity"]
    assert after["operator_holds"] == holds
    for version, value in inputs.items():
        assert {
            k: v for k, v in after["products"][version]["entry"].items() if k != "execution"
        } == value
