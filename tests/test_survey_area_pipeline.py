"""Exercise durable survey admission and source lineage through the tick interface."""

import json
from pathlib import Path

import pytest

import ingestion.survey_area_pipeline as pipeline
from ingestion.direct_odm_batch_entry import DirectOdmBatchEntryContext
from ingestion.store import CatalogStore


def context(root, submit=True):
    return DirectOdmBatchEntryContext(
        metadata={},
        report_directory=root,
        batch_id="legacy",
        submit=submit,
        store_kind="local",
        store_root=root / "catalog",
        titiler_url="http://tiles",
        batch_api=object(),
    )


def policy(root):
    (root / "survey-area-policy.json").write_text(
        json.dumps(
            dict(
                schema_version=1,
                enabled=True,
                approved_by="test-operator",
                bucket="ihv-cenic",
                processing_revision="v1",
                seed_prefixes=[],
            )
        )
    )


def test_disabled_policy_has_no_external_calls(tmp_path, monkeypatch):
    """Disabled or absent policies perform no external operations or state writes."""
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))
    assert pipeline.advance_survey_areas(context(tmp_path)) is None
    policy(tmp_path)
    assert pipeline.advance_survey_areas(context(tmp_path, submit=False)) is None
    assert not (tmp_path / "survey-areas").exists()


def test_tick_reuses_existing_physical_sources_and_retains_other_versions(
    tmp_path, monkeypatch
):
    """Held sources remain visible without creating products or rewriting old records."""
    policy(tmp_path)
    store = CatalogStore.from_path(tmp_path / "catalog")
    sources = [
        dict(
            status="held",
            capture="DJI_202607151100_001",
            prefix="IHV_UPLOAD/_unsorted/M3M/DJI_202607151100_001/",
            capture_date="2026-07-15",
        )
    ]
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: (object(), store, []))
    monkeypatch.setattr(pipeline, "_collect_sources", lambda *args: sources)
    monkeypatch.setattr(
        pipeline,
        "_discover",
        lambda *args: dict(
            candidates=[], held=[dict(reason="incomplete")], boundary_revision="a" * 64
        ),
    )
    assert pipeline.advance_survey_areas(context(tmp_path))["entries"] == []
    state = json.loads((tmp_path / "survey-areas/state.json").read_text())
    assert state["products"] == {}
    assert state["discovery"]["held"] == [dict(reason="incomplete")]


def test_invalid_policy_fails_before_runtime(tmp_path, monkeypatch):
    """Invalid activation settings fail before constructing external clients."""
    policy(tmp_path)
    data = json.loads((tmp_path / "survey-area-policy.json").read_text())
    data["bucket"] = "other-bucket"
    (tmp_path / "survey-area-policy.json").write_text(json.dumps(data))
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))
    with pytest.raises(ValueError, match="policy"):
        pipeline.advance_survey_areas(context(tmp_path))


def _candidate_sources():
    """Provide one qualified planner contract and its corresponding physical source."""
    from test_survey_area_planning import _inputs
    from copy import deepcopy

    inputs = _inputs(1)
    candidate = {
        k: deepcopy(inputs[k]) for k in ("selection", "source_inputs", "header_sources")
    }
    member = candidate["source_inputs"][0]
    source = dict(
        status="qualified",
        capture=member["source"],
        prefix=member["set_prefix"],
        capture_date="2026-09-25",
        inventory_sha256=member["source_manifest_sha256"],
        objects=deepcopy(candidate["selection"]["source_objects"]),
        families=[dict(position=[-122.89, 38.46], captured_at="2026-09-25T19:00:00Z")],
    )
    member["dataset_id"] = pipeline._physical_id(source, "ihv-cenic", [])
    return candidate, [source]


def test_admission_is_durable_idempotent_and_resumes_map_readback(tmp_path, monkeypatch):
    """A published product waits for its map tile and never receives another identity."""
    policy(tmp_path)
    candidate, sources = _candidate_sources()
    store = CatalogStore.from_path(tmp_path / "catalog")
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: (object(), store, []))
    monkeypatch.setattr(pipeline, "_collect_sources", lambda *args: sources)
    monkeypatch.setattr(
        pipeline,
        "_discover",
        lambda *args: dict(candidates=[candidate], held=[], boundary_revision="b" * 64),
    )
    submitted = []

    def advance(entry, *, context):
        admission = list((tmp_path / "survey-areas/admissions").glob("*.json"))
        assert len(admission) == 1
        frozen = json.loads(admission[0].read_text())
        assert (
            pipeline.sha256(Path(frozen["header_review_uri"]).read_bytes()).hexdigest()
            == entry["native_header_review"]["evidence_sha256"]
        )
        if entry.get("execution", {}).get("state") != "completed":
            submitted.append(entry["dataset_id"])
        entry["execution"] = dict(state="completed", report_paths={})

    monkeypatch.setattr(pipeline, "advance_direct_odm_batch_entry", advance)
    attempts = []

    def readback(*args):
        attempts.append(1)
        if len(attempts) == 1:
            raise TimeoutError("temporary tile delay")
        return {"status": "passed"}

    monkeypatch.setattr(pipeline, "published_map_readback", readback)
    first = pipeline.advance_survey_areas(context(tmp_path))["entries"]
    assert first[0]["state"] == "awaiting_map"
    second = pipeline.advance_survey_areas(context(tmp_path))["entries"]
    assert second[0]["state"] == "completed"
    assert len(submitted) == 1
    assert len(store.dataset_queries.list()) == 1
    physical = store.dataset_queries.list()[0]
    assert physical.data["storage_uri"].rstrip("/") == "s3://ihv-cenic/" + sources[0][
        "prefix"
    ].rstrip("/")
    state = json.loads((tmp_path / "survey-areas/state.json").read_text())
    assert len(state["products"]) == 1
    assert state["products"][first[0]["version"]]["map_readback"]["status"] == "passed"
    assert pipeline.advance_survey_areas(context(tmp_path))["entries"] == []


def test_discovery_outage_does_not_starve_admitted_products(tmp_path, monkeypatch):
    """A source timeout leaves existing processing and publication work runnable."""
    policy(tmp_path)
    store = CatalogStore.from_path(tmp_path / "catalog")
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: (object(), store, []))
    monkeypatch.setattr(
        pipeline, "_collect_sources", lambda *_: (_ for _ in ()).throw(TimeoutError())
    )
    root = tmp_path / "survey-areas"
    root.mkdir()
    admission = root / "admission.json"
    admission.write_text(json.dumps(dict(version="a" * 64, metadata={}, entry={}, plan={})))
    (root / "state.json").write_text(
        json.dumps(
            dict(
                schema_version=1,
                products={
                    "a" * 64: dict(
                        admission=str(admission),
                        admission_sha256=pipeline.sha256(admission.read_bytes()).hexdigest(),
                        entry={"execution": {"state": "odm_submitted"}},
                        state="odm_submitted",
                    )
                },
            )
        )
    )
    advanced = []

    def advance(entry, *, context):
        advanced.append(True)

    monkeypatch.setattr(pipeline, "advance_direct_odm_batch_entry", advance)
    assert (
        pipeline.advance_survey_areas(context(tmp_path))["entries"][0]["state"]
        == "odm_submitted"
    )
    assert advanced == [True]


def test_source_refresh_requires_stability_and_restarts_changed_inventory(
    tmp_path, monkeypatch
):
    """Changed uploads cannot reuse old qualification; the cursor survives every tick."""
    from types import SimpleNamespace

    inv = dict(
        prefix="IHV_UPLOAD/_unsorted/M3M/DJI_202607151110_001/",
        capture="DJI_202607151110_001",
        bucket="ihv-cenic",
        objects=[dict(key="photo.JPG", size=1, etag='"' + "a" * 32 + '"')],
        inventory_sha256="a" * 64,
    )
    data = dict(
        schema_version=1,
        products={},
        sources={inv["prefix"]: dict(status="pending")},
        crawl={"queue": []},
    )
    client = SimpleNamespace(list_objects_v2=lambda **_: dict(CommonPrefixes=[]))
    monkeypatch.setattr(pipeline, "source_inventory", lambda *_args, **_kw: inv)
    calls = []

    def review(*args, **kw):
        calls.append(True)
        return dict(status="qualified", inventory_sha256=inv["inventory_sha256"])

    monkeypatch.setattr(pipeline, "advance_survey_source_review", review)
    assert (
        pipeline._collect_sources(client, dict(bucket="ihv-cenic"), data, tmp_path)[0][
            "status"
        ]
        == "pending"
    )
    assert calls == []
    data["sources"][inv["prefix"]]["stable_since"] -= 7201
    assert (
        pipeline._collect_sources(client, dict(bucket="ihv-cenic"), data, tmp_path)[0][
            "status"
        ]
        == "qualified"
    )
    assert calls == [True]
    inv["inventory_sha256"] = "b" * 64
    assert (
        pipeline._collect_sources(client, dict(bucket="ihv-cenic"), data, tmp_path)[0][
            "status"
        ]
        == "pending"
    )
    assert calls == [True]


def test_orphan_admission_is_adopted_after_approval_time_changes(tmp_path, monkeypatch):
    """A crash after the immutable write resumes the original approval."""
    policy(tmp_path)
    candidate, sources = _candidate_sources()
    store = CatalogStore.from_path(tmp_path / "catalog")
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: (object(), store, []))
    monkeypatch.setattr(pipeline, "_collect_sources", lambda *args: sources)
    monkeypatch.setattr(
        pipeline,
        "_discover",
        lambda *args: dict(candidates=[candidate], held=[], boundary_revision="b" * 64),
    )
    builder = pipeline.build_survey_area_plan
    times = []

    def plan(**kw):
        value = builder(**kw)
        times.append(len(times) + 1)
        value["entry"]["approval"]["approved_at"] = f"2026-10-{20 + len(times):02}T00:00:00Z"
        return value

    monkeypatch.setattr(pipeline, "build_survey_area_plan", plan)
    immutable = pipeline._immutable
    crashed = []

    def persist(path, raw):
        immutable(path, raw)
        if path.parent.name == "admissions" and not crashed:
            crashed.append(True)
            raise RuntimeError("injected interruption after immutable write")

    monkeypatch.setattr(pipeline, "_immutable", persist)
    called = []

    def advance(entry, *, context):
        called.append(entry["approval"]["approved_at"])
        entry["execution"]["state"] = "odm_submitted"

    monkeypatch.setattr(pipeline, "advance_direct_odm_batch_entry", advance)
    assert pipeline.advance_survey_areas(context(tmp_path))["entries"] == []
    result = pipeline.advance_survey_areas(context(tmp_path))["entries"]
    assert result[0]["state"] == "odm_submitted"
    assert called == ["2026-10-21T00:00:00Z"]


def test_mutable_entry_cannot_change_frozen_processing_inputs(tmp_path, monkeypatch):
    """Source drift in the mutable journal never reaches the execution owner."""
    policy(tmp_path)
    candidate, sources = _candidate_sources()
    store = CatalogStore.from_path(tmp_path / "catalog")
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: (object(), store, []))
    monkeypatch.setattr(pipeline, "_collect_sources", lambda *args: sources)
    monkeypatch.setattr(
        pipeline,
        "_discover",
        lambda *args: dict(candidates=[candidate], held=[], boundary_revision="b" * 64),
    )
    called = []

    def advance(entry, *, context):
        called.append(True)
        entry["execution"]["state"] = "odm_submitted"

    monkeypatch.setattr(pipeline, "advance_direct_odm_batch_entry", advance)
    pipeline.advance_survey_areas(context(tmp_path))
    path = tmp_path / "survey-areas/state.json"
    state = json.loads(path.read_text())
    product = next(iter(state["products"].values()))
    product["entry"]["set_prefix"] = "another/source"
    path.write_text(json.dumps(state))
    pipeline.advance_survey_areas(context(tmp_path))
    assert called == [True]
    state = json.loads(path.read_text())
    assert "immutable admission" in next(iter(state["products"].values()))["error"]["detail"]


def test_legacy_references_cannot_suppress_regeneration(tmp_path, monkeypatch):
    """Unverified legacy references are rejected before source or product operations."""
    policy(tmp_path)
    path = tmp_path / "survey-area-policy.json"
    settings = json.loads(path.read_text())
    settings["references"] = [{"dataset_id": "legacy"}]
    path.write_text(json.dumps(settings))
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))
    with pytest.raises(ValueError, match="policy"):
        pipeline.advance_survey_areas(context(tmp_path))
