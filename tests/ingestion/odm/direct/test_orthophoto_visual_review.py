"""Record our visual review of published orthophotos beside their COGs."""

from __future__ import annotations

from typing import Any

import pytest

from ingestion.odm.direct import orthophoto_visual_review as visual
from ingestion.odm.direct.orthophoto_quality_catalog import (
    CatalogMap,
    read_visual_review,
    visual_review_location,
)

PREFIX = "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS"
JOINT = CatalogMap(
    "derived-odm-20260727-big", f"{PREFIX}/0727/odm.cog.tif", "2026-07-27", "rgb"
)
REPAIR = CatalogMap("derived-odm-cd-repair", f"{PREFIX}/1213/odm.cog.tif", "2025-12-13", "rgb")
NOW = "2026-12-24T19:00:00Z"


def _record(
    reviews: list[dict[str, Any]], **options: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Record the reviews against two published maps, and return the summary and writes."""

    written: dict[str, Any] = {}
    summary = visual.record_visual_reviews(
        reviews,
        reviewed_by="ihv",
        maps=[JOINT, REPAIR],
        write=written.__setitem__,
        now=lambda: NOW,
        **options,
    )
    return summary, written


def test_an_approval_with_left_out_blocks_is_written_beside_its_cog() -> None:
    """The record names the map, our decision, the blocks it leaves out, and when."""

    summary, written = _record(
        [
            {
                "dataset_id": JOINT.dataset_id,
                "status": "approved",
                "exclude_blocks": ["Q"],
                "reviewed_on": "2026-12-22",
                "note": "Publishable as it is. Q looks odd.",
            }
        ]
    )

    location = visual_review_location(JOINT.orthophoto)
    assert written == {
        location: {
            "schema_version": visual.SCHEMA_VERSION,
            "kind": "visual_review",
            "dataset_id": JOINT.dataset_id,
            "orthophoto": JOINT.orthophoto,
            "capture_date": "2026-07-27",
            "status": "approved",
            "exclude_blocks": ["Q"],
            "reviewed_by": "ihv",
            "reviewed_on": "2026-12-22",
            "note": "Publishable as it is. Q looks odd.",
            "recorded_at": NOW,
        }
    }
    assert summary == {
        "recorded": [
            {
                "dataset_id": JOINT.dataset_id,
                "status": "approved",
                "exclude_blocks": ["Q"],
                "location": location,
            }
        ],
        "refused": [],
    }


def test_a_review_without_a_date_takes_the_date_of_the_run() -> None:
    """A rejection with no date or note records the UTC date of the run."""

    _summary, written = _record([{"dataset_id": REPAIR.dataset_id, "status": "rejected"}])

    record = written[visual_review_location(REPAIR.orthophoto)]
    assert record["reviewed_on"] == "2026-12-24"
    assert record["note"] == ""
    assert record["exclude_blocks"] == []


def test_each_bad_request_is_refused_and_the_others_are_written() -> None:
    """An unknown map, a bad status, a rejection with blocks, or a repeated map is refused."""

    summary, written = _record(
        [
            {"dataset_id": "derived-odm-unknown", "status": "approved"},
            {"dataset_id": JOINT.dataset_id, "status": "maybe"},
            {"dataset_id": JOINT.dataset_id, "status": "rejected", "exclude_blocks": ["Q"]},
            {"dataset_id": REPAIR.dataset_id, "status": "approved"},
            {"dataset_id": REPAIR.dataset_id, "status": "rejected"},
        ]
    )

    assert list(written) == [visual_review_location(REPAIR.orthophoto)]
    assert [item["dataset_id"] for item in summary["recorded"]] == [REPAIR.dataset_id]
    assert summary["refused"] == [
        {"dataset_id": "derived-odm-unknown", "reason": "not a published orthophoto"},
        {"dataset_id": JOINT.dataset_id, "reason": "status must be approved or rejected"},
        {"dataset_id": JOINT.dataset_id, "reason": "only an approval leaves out blocks"},
        {"dataset_id": REPAIR.dataset_id, "reason": "named twice in one run"},
    ]


def test_a_dry_run_writes_nothing() -> None:
    """The summary still lists the record and its location."""

    summary, written = _record(
        [{"dataset_id": REPAIR.dataset_id, "status": "approved"}], dry_run=True
    )

    assert written == {}
    assert summary["recorded"][0]["location"] == visual_review_location(REPAIR.orthophoto)


def test_a_review_needs_a_reviewer() -> None:
    """The record must say whose eyes approved the map."""

    with pytest.raises(ValueError, match="reviewed_by"):
        visual.record_visual_reviews(
            [], reviewed_by=" ", maps=[], write=lambda location, record: None
        )


def test_the_written_record_qualifies_the_map_as_a_reference() -> None:
    """The reference lookup reads back what the recorder wrote, at the same location."""

    _summary, written = _record(
        [{"dataset_id": JOINT.dataset_id, "status": "approved", "exclude_blocks": ["Q"]}]
    )

    class Client:
        """Serve the written records as S3 objects."""

        def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
            """Return one written record as a JSON body."""

            import io
            import json

            return {"Body": io.BytesIO(json.dumps(written[f"s3://{Bucket}/{Key}"]).encode())}

    found = read_visual_review(JOINT.orthophoto, Client())

    assert found is not None
    assert (found["status"], found["exclude_blocks"]) == ("approved", ["Q"])


def test_record_from_catalog_reads_the_published_maps_once(monkeypatch) -> None:
    """The run reads the catalog in one transaction, closes it, and then writes."""

    events: list[str] = []

    class Cursor:
        """Return the two published maps."""

        def __enter__(self) -> Cursor:
            """Use the cursor as its own context."""

            return self

        def __exit__(self, *exc: object) -> None:
            """Close nothing."""

        def execute(self, sql: str, params: Any = None) -> None:
            """Record the query."""

            events.append("select")

        def fetchall(self) -> list[tuple[str, ...]]:
            """Return the rows of both maps."""

            return [tuple(vars(JOINT).values()), tuple(vars(REPAIR).values())]

    class Connection:
        """Hand out the cursor and record the end of the transaction."""

        def cursor(self) -> Cursor:
            """Return the cursor."""

            return Cursor()

        def rollback(self) -> None:
            """Record the rollback."""

            events.append("rollback")

    class Store:
        """A live catalog store with one connection."""

        schema = "gis"
        connection = Connection()

        def close(self) -> None:
            """Record the close."""

            events.append("close")

    monkeypatch.setattr(visual.LiveCatalogStore, "from_env", classmethod(lambda cls: Store()))
    monkeypatch.setattr(
        visual, "write_json_report", lambda location, record: events.append("write")
    )

    summary = visual.record_from_catalog(
        [{"dataset_id": REPAIR.dataset_id, "status": "approved"}], reviewed_by="ihv"
    )

    assert [item["dataset_id"] for item in summary["recorded"]] == [REPAIR.dataset_id]
    assert events == ["select", "rollback", "close", "write"]
