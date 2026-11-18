"""Exercise bounded source-review priority without replacing native qualification rules."""

from datetime import date, timedelta
import json
from types import SimpleNamespace

import pytest

import ingestion.workflows.survey_source_collection as collection


@pytest.fixture
def source_queue(tmp_path, monkeypatch):
    """Supply stable source inventories and a controlled review clock through the collector."""
    prefixes = [
        f"IHV/SORTED/UGCS/Big-1/{day}/m3m/DJI_{day:%Y%m%d}1200_001/"
        for day in (date(2026, 1, 1) + timedelta(days=i) for i in range(24))
    ]
    state = {
        "sources": {
            p: {"status": "pending", "inventory_sha256": "a" * 64, "stable_since": 0}
            for p in prefixes
        },
        "source_cursor": 0,
        "products": {"existing": {"state": "completed"}},
        "operator_holds": [{"capture_date": "2026-06-22", "area_name": "Big 2"}],
    }
    clock = SimpleNamespace(seconds=0, slow=None)
    inventories = []
    reviews = []
    monkeypatch.setattr(collection, "_crawl", lambda *_: None)
    monkeypatch.setattr(
        collection,
        "time",
        SimpleNamespace(monotonic=lambda: clock.seconds, time=lambda: 10000),
    )

    def inventory(client, prefix, *, bucket):
        """Record the bounded physical inventories considered by the real collector."""
        inventories.append(prefix)
        return {
            "prefix": prefix,
            "bucket": bucket,
            "inventory_sha256": "a" * 64,
            "objects": [{"key": prefix + "image.JPG", "size": 8, "etag": "b" * 32}],
        }

    def advance(client, value, root, *, budget_seconds):
        """Keep qualification outcomes fixed while exposing scheduler ordering and budgets."""
        prefix = value["prefix"]
        reviews.append((prefix, budget_seconds))
        if prefix == clock.slow:
            clock.seconds += 121
        return {"status": state["sources"][prefix]["status"]}

    monkeypatch.setattr(collection, "source_inventory", inventory)
    monkeypatch.setattr(collection, "advance_survey_source_review", advance)
    return SimpleNamespace(
        prefixes=prefixes,
        state=state,
        clock=clock,
        inventories=inventories,
        reviews=reviews,
        root=tmp_path,
        collect=lambda: collection.collect_survey_sources(
            object(), {"bucket": "ihv-cenic"}, state, tmp_path
        ),
    )


def test_unfinished_layout_precedes_an_expensive_ordinary_review(source_queue):
    """A nearly qualified source outside the normal window advances before the tick expires."""
    q = source_queue
    layout = q.prefixes[20]
    q.state["sources"][layout]["status"] = "pending_layout"
    q.clock.slow = q.prefixes[0]
    q.collect()
    assert q.inventories == [layout, q.prefixes[0]]
    assert 0 < q.reviews[0][1] <= 30
    assert 0 < q.reviews[1][1] <= 120
    assert q.state["source_cursor"] == 1
    assert q.state["products"] == {"existing": {"state": "completed"}}
    assert q.state["operator_holds"][0]["capture_date"] == "2026-06-22"


def test_layout_priority_rotates_and_keeps_the_original_inventory_cap(source_queue):
    """Unfinished layouts share priority while ordinary sources retain cursor turns."""
    q = source_queue
    for prefix in q.prefixes[20:22]:
        q.state["sources"][prefix]["status"] = "pending_layout"
    q.collect()
    assert q.inventories[0] == q.prefixes[20]
    assert len(q.inventories) == len(set(q.inventories)) == 16
    assert q.state["source_cursor"] == 15
    q.inventories.clear()
    q.collect()
    assert q.inventories[0] == q.prefixes[21]
    assert len(q.inventories) == len(set(q.inventories)) == 16
    assert q.state["source_cursor"] != 15


def test_ordinary_review_order_is_unchanged_without_pending_layouts(source_queue):
    """The ordinary review order and source cap remain intact without priority."""
    q = source_queue
    q.collect()
    assert q.inventories == q.prefixes[:16]
    assert q.state["source_cursor"] == 16
    assert "layout_cursor" not in q.state


@pytest.mark.parametrize("deferred", ["retry", "held"])
def test_layout_priority_preserves_retry_delays_and_holds(source_queue, deferred):
    """An unfinished review cannot gain priority by bypassing a retry delay or source hold."""
    q = source_queue
    target = q.prefixes[20]
    item = q.state["sources"][target]
    if deferred == "retry":
        item.update(status="pending_layout", retry_after=10600)
    else:
        path = q.root / "held.json"
        path.write_text(json.dumps({"status": "held", "reason": "existing_hold"}))
        item.update(status="held", report=str(path))
    q.collect()
    assert q.inventories == q.prefixes[:16]
    assert item["status"] == ("pending_layout" if deferred == "retry" else "held")
    assert q.state["source_cursor"] == 16


def qualified_companion(q, target):
    """Add a qualified flight on the target date without qualifying the target itself."""
    peer = target.replace("1200_001", "1300_002")
    report = q.root / (target.rstrip("/").split("/")[-1] + "-peer.json")
    report.write_text(json.dumps({"status": "qualified"}))
    q.state["sources"][peer] = {
        "status": "qualified",
        "report": str(report),
        "inventory_sha256": "a" * 64,
        "stable_since": 0,
    }
    q.state["sources"][target]["report"] = str(q.root / "pending-native.json")
    return peer


def test_stable_companion_advances_without_releasing_same_day_hold(source_queue):
    """A pending flight outside the cursor window advances but still holds its whole day."""
    q = source_queue
    target = q.prefixes[20]
    peer = qualified_companion(q, target)
    q.clock.slow = q.prefixes[0]
    result = q.collect()
    assert q.inventories == [target, q.prefixes[0]]
    assert 0 < q.reviews[0][1] <= 30
    assert q.state["source_cursor"] == 1
    assert {r["status"] for r in result if r["prefix"] in {target, peer}} == {"pending"}
    assert q.state["products"] == {"existing": {"state": "completed"}}
    assert q.state["operator_holds"][0]["capture_date"] == "2026-06-22"


def test_layouts_and_companions_share_priority_without_starving_ordinary_sources(source_queue):
    """Both unfinished stages receive turns while the ordinary cursor keeps moving."""
    q = source_queue
    companion, layout = q.prefixes[20:22]
    qualified_companion(q, companion)
    q.state["sources"][layout]["status"] = "pending_layout"
    q.clock.slow = q.prefixes[0]
    q.collect()
    assert q.inventories == [layout, q.prefixes[0]]
    q.inventories.clear()
    q.clock.seconds = 0
    q.clock.slow = q.prefixes[1]
    q.collect()
    assert q.inventories == [companion, q.prefixes[1]]
    assert q.state["source_cursor"] == 2


def test_companion_priority_rotates_with_the_existing_source_cap(source_queue):
    """Stable companions share one bounded slot rather than consuming the whole tick."""
    q = source_queue
    for target in q.prefixes[20:22]:
        qualified_companion(q, target)
    q.collect()
    assert q.inventories[0] == q.prefixes[20]
    assert len(q.inventories) == len(set(q.inventories)) == 16
    q.inventories.clear()
    q.collect()
    assert q.inventories[0] == q.prefixes[21]
    assert len(q.inventories) == len(set(q.inventories)) == 16


@pytest.mark.parametrize("excluded", ["retry", "unstable", "no_report", "no_peer", "held"])
def test_companion_priority_requires_stable_started_review_and_qualified_peer(
    source_queue, excluded
):
    """Priority cannot bypass stability, retry delays, native review or existing holds."""
    q = source_queue
    target = q.prefixes[20]
    peer = qualified_companion(q, target)
    item = q.state["sources"][target]
    if excluded == "retry":
        item["retry_after"] = 10600
    elif excluded == "unstable":
        item["stable_since"] = 9999
    elif excluded == "no_report":
        item.pop("report")
    elif excluded == "no_peer":
        q.state["sources"][peer]["status"] = "pending"
    else:
        report = q.root / "held-companion.json"
        report.write_text(json.dumps({"status": "held", "reason": "existing_hold"}))
        item.update(status="held", report=str(report))
    q.collect()
    assert q.inventories == q.prefixes[:16]
    assert q.state["source_cursor"] == 16
