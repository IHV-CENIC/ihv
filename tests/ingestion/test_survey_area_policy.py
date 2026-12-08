"""Validate the survey activation policy and its reviewed records before the tick runs."""

import pytest

import ingestion.workflows.survey_area_pipeline as pipeline
import ingestion.workflows.survey_source_collection as collection
from ingestion.catalog.store import CatalogStore
from tests.support.survey_area_pipeline_support import context, policy


def test_disabled_policy_has_no_external_calls(tmp_path, monkeypatch):
    """Disabled or absent policies perform no external operations or state writes."""
    monkeypatch.setattr(pipeline, "_runtime", lambda *_: pytest.fail("unexpected runtime"))
    assert pipeline.advance_survey_areas(context(tmp_path)) is None
    policy(tmp_path)
    assert pipeline.advance_survey_areas(context(tmp_path, submit=False)) is None
    assert not (tmp_path / "survey-areas").exists()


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
