"""Exercise bounded source-review priority without replacing native qualification rules."""

from datetime import date, timedelta
import json
from types import SimpleNamespace

import pytest

import ingestion.survey_area_pipeline as pipeline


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
    monkeypatch.setattr(pipeline, "_crawl", lambda *_: None)
    monkeypatch.setattr(
        pipeline,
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

    monkeypatch.setattr(pipeline, "source_inventory", inventory)
    monkeypatch.setattr(pipeline, "advance_survey_source_review", advance)
    return SimpleNamespace(
        prefixes=prefixes,
        state=state,
        clock=clock,
        inventories=inventories,
        reviews=reviews,
        root=tmp_path,
        collect=lambda: pipeline._collect_sources(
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
