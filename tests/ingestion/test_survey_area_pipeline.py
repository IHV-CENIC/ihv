"""Exercise durable survey admission and source lineage through the tick interface."""

import json
from pathlib import Path

import pytest

import ingestion.workflows.survey_area_pipeline as pipeline
import ingestion.workflows.survey_source_collection as collection
from ingestion.odm.direct_odm_batch_entry import DirectOdmBatchEntryContext
from ingestion.catalog.store import CatalogStore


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


def policy(root, **changes):
    """Write the test activation policy with any changed or added settings."""
    settings = dict(
        schema_version=1,
        enabled=True,
        approved_by="test-operator",
        bucket="ihv-cenic",
        processing_revision="v1",
        seed_prefixes=[],
    )
    (root / "survey-area-policy.json").write_text(json.dumps({**settings, **changes}))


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
    monkeypatch.setattr(collection, "collect_survey_sources", lambda *args: sources)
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
    policy(tmp_path, bucket="other-bucket")
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))
    with pytest.raises(ValueError, match="policy"):
        pipeline.advance_survey_areas(context(tmp_path))


def test_duplicate_reviewed_launch_bindings_fail_before_runtime(tmp_path, monkeypatch):
    """One capture cannot receive two overlapping launch decisions."""
    rule = {
        "prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202607151100_001/",
        "inventory_sha256": "a" * 64,
        "capture_uuids": ["b" * 32],
    }
    policy(tmp_path, launch_exclusions=[rule, rule])
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))

    with pytest.raises(ValueError, match="launch exclusion"):
        pipeline.advance_survey_areas(context(tmp_path))


def _source_choice(**changes):
    """Return one valid reviewed source choice for the July 15 Big 2 test area."""
    choice = {
        "capture_date": "2026-07-15",
        "area_name": "Big 2/Still boundary",
        "sources": [
            {
                "prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202607151100_001/",
                "inventory_sha256": "a" * 64,
            },
            {
                "prefix": "IHV/SORTED/UGCS/Big-2/2026-07-15/m3m/DJI_202607151130_002/",
                "inventory_sha256": "b" * 64,
            },
        ],
        "use": ["DJI_202607151130_002"],
    }
    choice.update(changes)
    return choice


@pytest.mark.parametrize(
    "area", ["Big 2/Still boundary", "Big 2/Still boundary+Big 3/Still boundary"]
)
def test_reviewed_source_choices_reach_discovery_by_date_and_area(tmp_path, monkeypatch, area):
    """Each valid choice reaches discovery under its date and Big route or route group."""
    policy(tmp_path, source_selections=[_source_choice(area_name=area)])
    seen = []
    store = CatalogStore.from_path(tmp_path / "catalog")
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: (object(), store, []))
    monkeypatch.setattr(collection, "collect_survey_sources", lambda *args: [])

    def discover(sources, boundaries, store, launch_exclusions, source_selections):
        """Record the choices that discovery receives."""
        seen.append(source_selections)
        return dict(candidates=[], held=[], boundary_revision="a" * 64)

    monkeypatch.setattr(pipeline, "_discover", discover)

    pipeline.advance_survey_areas(context(tmp_path))

    assert seen == [{("2026-07-15", area): _source_choice(area_name=area)}]


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"use": []}, id="empty-use"),
        pytest.param({"use": ["DJI_202607151200_003"]}, id="use-outside-sources"),
        pytest.param({"use": ["DJI_202607151130_002"] * 2}, id="repeated-use"),
        pytest.param({"use": [["DJI_202607151130_002"]]}, id="use-not-a-name"),
        pytest.param({"capture_date": "2026-13-45"}, id="not-a-calendar-date"),
        pytest.param({"area_name": "Big 5/Still boundary"}, id="unknown-area"),
        pytest.param(
            {"area_name": "Big 3/Still boundary+Big 2/Still boundary"},
            id="route-group-out-of-order",
        ),
        pytest.param(
            {"area_name": "Big 2/Still boundary+Big 2/Still boundary"},
            id="route-group-repeats-a-route",
        ),
        pytest.param({"area_name": "Big 2/Still boundary+"}, id="route-group-empty-part"),
        pytest.param(
            {"area_name": "Big 2/Still boundary+C High PG boundary"},
            id="route-group-other-route",
        ),
        pytest.param({"capture_date": "July 15"}, id="bad-date"),
        pytest.param({"sources": []}, id="no-sources"),
        pytest.param(
            {"sources": [{"prefix": "IHV_UPLOAD/x/", "inventory_sha256": "a" * 64}]},
            id="not-a-source-prefix",
        ),
        pytest.param(
            {
                "sources": [
                    {
                        "prefix": "IHV_UPLOAD/_unsorted/M3M/DJI_202607151130_002/",
                        "inventory_sha256": "short",
                    }
                ]
            },
            id="bad-inventory-hash",
        ),
        pytest.param({"reviewer": "someone"}, id="unknown-key"),
    ],
)
def test_invalid_source_choice_fails_before_runtime(tmp_path, monkeypatch, changes):
    """An invalid reviewed choice fails before any external client starts."""
    policy(tmp_path, source_selections=[_source_choice(**changes)])
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))

    with pytest.raises(ValueError, match="source selection"):
        pipeline.advance_survey_areas(context(tmp_path))


@pytest.mark.parametrize(
    "areas",
    [
        pytest.param(("Big 2/Still boundary", "Big 2/Still boundary"), id="one-route"),
        pytest.param(
            ("Big 2/Still boundary", "Big 2/Still boundary+Big 3/Still boundary"),
            id="route-and-group",
        ),
        pytest.param(
            (
                "Big 1/Still boundary+Big 2/Still boundary",
                "Big 2/Still boundary+Big 3/Still boundary",
            ),
            id="two-groups",
        ),
    ],
)
def test_two_source_choices_that_share_a_big_route_on_one_date_fail_before_runtime(
    tmp_path, monkeypatch, areas
):
    """A Big route on one date can be in only one reviewed source choice."""
    policy(tmp_path, source_selections=[_source_choice(area_name=area) for area in areas])
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))

    with pytest.raises(ValueError, match="source selection repeats"):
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
    monkeypatch.setattr(collection, "collect_survey_sources", lambda *args: sources)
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
        collection, "collect_survey_sources", lambda *_: (_ for _ in ()).throw(TimeoutError())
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


@pytest.fixture
def running_surveys(tmp_path, monkeypatch):
    """Retain three immutable admissions with unchanged pending metadata executions."""
    policy(tmp_path)
    root = tmp_path / "survey-areas"
    root.mkdir()
    versions = [letter * 64 for letter in "abc"]
    products = {}
    for index, version in enumerate(versions):
        entry = {"dataset_id": f"survey-{index}"}
        admission = root / (version + ".json")
        admission.write_text(
            json.dumps(dict(version=version, metadata={}, entry=entry, plan={}))
        )
        products[version] = dict(
            admission=str(admission),
            admission_sha256=pipeline.sha256(admission.read_bytes()).hexdigest(),
            entry={**entry, "execution": {"state": "odm_metadata_submitted", "events": []}},
            state="odm_metadata_submitted",
        )
    state_path = root / "state.json"
    state_path.write_text(
        json.dumps(
            dict(
                schema_version=1,
                products=products,
                discovery=dict(held=[], boundary_revision="d" * 64),
                admission_errors=[],
            )
        )
    )
    store = CatalogStore.from_path(tmp_path / "catalog")
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: (object(), store, []))
    monkeypatch.setattr(collection, "collect_survey_sources", lambda *_: [])
    monkeypatch.setattr(
        pipeline,
        "_discover",
        lambda *_: dict(candidates=[], held=[], boundary_revision="d" * 64),
    )
    return state_path, versions


def test_unchanged_products_share_one_final_checkpoint(tmp_path, monkeypatch, running_surveys):
    """Unchanged product checks avoid repeated full-journal writes within a tick."""
    state_path, versions = running_surveys
    monkeypatch.setattr(pipeline, "advance_direct_odm_batch_entry", lambda *_a, **_k: None)
    write = pipeline.write_json_object_atomically
    checkpoints = []

    def checkpoint(path, value):
        """Count actual journal replacements while preserving their disk effects."""
        if path == state_path:
            checkpoints.append(json.loads(json.dumps(value)))
        write(path, value)

    monkeypatch.setattr(pipeline, "write_json_object_atomically", checkpoint)
    result = pipeline.advance_survey_areas(context(tmp_path))
    assert len(checkpoints) == 1
    assert [row["version"] for row in result["entries"]] == versions
    persisted = json.loads(state_path.read_text())
    assert persisted == checkpoints[0]
    assert persisted["discovery"] == dict(held=[], boundary_revision="d" * 64)
    assert all(row["state"] == "odm_metadata_submitted" for row in result["entries"])


@pytest.mark.parametrize("change", ["transition", "nested", "clear_error", "error"])
def test_product_changes_survive_a_later_tick_interruption(
    tmp_path, monkeypatch, running_surveys, change
):
    """Transitions, nested changes and error updates persist before the next product."""
    state_path, versions = running_surveys
    if change == "clear_error":
        state = json.loads(state_path.read_text())
        state["products"][versions[0]]["error"] = {"error_type": "TimeoutError"}
        state_path.write_text(json.dumps(state))

    def advance(entry, *, context):
        """Change the first product and interrupt before the second can finish."""
        if entry["dataset_id"] != "survey-0":
            raise KeyboardInterrupt("stop after the first product")
        if change == "transition":
            entry["execution"]["state"] = "local_odm_submitted"
        elif change == "nested":
            entry["execution"]["events"].append({"stage": "metadata_checked"})
        elif change == "error":
            raise ValueError("metadata result changed")

    monkeypatch.setattr(pipeline, "advance_direct_odm_batch_entry", advance)
    with pytest.raises(KeyboardInterrupt, match="first product"):
        pipeline.advance_survey_areas(context(tmp_path))
    state = json.loads(state_path.read_text())
    first = state["products"][versions[0]]
    if change == "transition":
        assert first["state"] == "local_odm_submitted"
    elif change == "nested":
        assert first["entry"]["execution"]["events"] == [{"stage": "metadata_checked"}]
    elif change == "clear_error":
        assert "error" not in first
    else:
        assert first["error"] == dict(
            error_type="ValueError", detail="metadata result changed"
        )
    assert state["products"][versions[1]]["state"] == "odm_metadata_submitted"


@pytest.mark.parametrize("change", ["discovery", "error"])
def test_global_survey_updates_survive_later_product_interruption(
    tmp_path, monkeypatch, running_surveys, change
):
    """New discovery results and failures persist even when the first product is unchanged."""
    state_path, versions = running_surveys
    if change == "discovery":
        monkeypatch.setattr(
            pipeline,
            "_discover",
            lambda *_: dict(
                candidates=[], held=[dict(reason="pending_source")], boundary_revision="e" * 64
            ),
        )
    else:

        def unavailable(*_args):
            """Fail source collection without changing an admitted product."""
            raise TimeoutError("source unavailable")

        monkeypatch.setattr(collection, "collect_survey_sources", unavailable)

    def advance(entry, *, context):
        """Leave one product unchanged before interrupting the next check."""
        if entry["dataset_id"] != "survey-0":
            raise KeyboardInterrupt("after unchanged product")

    monkeypatch.setattr(pipeline, "advance_direct_odm_batch_entry", advance)
    with pytest.raises(KeyboardInterrupt, match="unchanged product"):
        pipeline.advance_survey_areas(context(tmp_path))
    state = json.loads(state_path.read_text())
    if change == "discovery":
        assert state["discovery"] == dict(
            held=[dict(reason="pending_source")], boundary_revision="e" * 64
        )
    else:
        assert state["discovery_error"] == dict(
            error_type="TimeoutError", detail="source unavailable"
        )
    assert state["products"][versions[0]]["state"] == "odm_metadata_submitted"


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
    monkeypatch.setattr(collection, "source_inventory", lambda *_args, **_kw: inv)
    calls = []

    def review(*args, **kw):
        calls.append(True)
        return dict(status="qualified", inventory_sha256=inv["inventory_sha256"])

    monkeypatch.setattr(collection, "advance_survey_source_review", review)
    assert (
        collection.collect_survey_sources(client, dict(bucket="ihv-cenic"), data, tmp_path)[0][
            "status"
        ]
        == "pending"
    )
    assert calls == []
    data["sources"][inv["prefix"]]["stable_since"] -= 7201
    assert (
        collection.collect_survey_sources(client, dict(bucket="ihv-cenic"), data, tmp_path)[0][
            "status"
        ]
        == "qualified"
    )
    assert calls == [True]
    inv["inventory_sha256"] = "b" * 64
    assert (
        collection.collect_survey_sources(client, dict(bucket="ihv-cenic"), data, tmp_path)[0][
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
    monkeypatch.setattr(collection, "collect_survey_sources", lambda *args: sources)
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
    monkeypatch.setattr(collection, "collect_survey_sources", lambda *args: sources)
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
    policy(tmp_path, references=[{"dataset_id": "legacy"}])
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))
    with pytest.raises(ValueError, match="policy"):
        pipeline.advance_survey_areas(context(tmp_path))
