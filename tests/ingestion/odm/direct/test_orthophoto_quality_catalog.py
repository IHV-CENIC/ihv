"""Find published orthophotos and the reference map of each block in the catalog."""

from __future__ import annotations

from collections.abc import Mapping
import io
import json
from typing import Any

import pytest

from ingestion.odm.direct import orthophoto_quality_catalog as catalog
from ingestion.odm.direct.orthophoto_quality_catalog import CatalogMap

PREFIX = "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS"
REVIEWED = CatalogMap("derived-odm-h4-20260717", f"{PREFIX}/H4/0717.tif", "2026-07-17", "rgb")


def _map(day: str, name: str = "") -> CatalogMap:
    """Return a published RGB map of one capture day."""

    return CatalogMap(f"derived-odm-{day}{name}", f"{PREFIX}/{day}{name}.cog.tif", day, "rgb")


class _Cursor:
    """Record the SQL and parameters of a cursor, and return the given rows."""

    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        """Keep the rows that ``fetchall`` returns."""

        self.rows = rows
        self.executed: list[tuple[str, Any]] = []

    def __enter__(self) -> _Cursor:
        """Use the cursor as its own context."""

        return self

    def __exit__(self, *exc: object) -> None:
        """Close nothing."""

    def execute(self, sql: str, params: Any = None) -> None:
        """Record one statement."""

        self.executed.append((" ".join(sql.split()), params))

    def fetchall(self) -> list[tuple[Any, ...]]:
        """Return the rows."""

        return self.rows


def test_published_maps_leave_out_held_maps_and_come_newest_first() -> None:
    """A hold sets needs_review, so only published COGs with a public asset are listed."""

    cursor = _Cursor([("derived-a", f"{PREFIX}/a.cog.tif", "2026-07-17", "rgb")])

    maps = catalog.published_orthophotos(cursor, "gis")

    assert maps == [CatalogMap("derived-a", f"{PREFIX}/a.cog.tif", "2026-07-17", "rgb")]
    [(sql, params)] = cursor.executed
    assert params is None
    assert "from gis.map_catalog_datasets d" in sql
    assert "d.processing_state = 'published'" in sql
    assert "d.asset_class = 'derived_raster'" in sql
    assert "like 'http%%'" in sql
    assert sql.endswith("order by d.capture_start desc, d.dataset_id")


def test_reference_candidates_keep_other_dates_of_the_same_modality_per_block() -> None:
    """Each block keeps its candidates closest in capture date first, once each, in one query.

    On December 24, 2026, a December map of H5 against the newest reference, from September,
    measured a false 4.9° turn from three windows. Against two December and January maps it
    measured 0.03° and 0.06 m. So the season of the reference counts more than its age.
    """

    newer, older = _map("2026-07-03"), _map("2026-06-01")
    cursor = _Cursor(
        [
            ("Cd", *vars(newer).values()),
            ("Cd", *vars(newer).values()),
            ("Cd", *vars(older).values()),
            ("H4", *vars(older).values()),
        ]
    )

    found = catalog.reference_candidates(cursor, "gis", blocks=["Cd", "H4"], reviewed=REVIEWED)

    assert found == {"Cd": [newer, older], "H4": [older]}
    [(sql, params)] = cursor.executed
    assert params == {
        "block_type": "vineyard_block",
        "blocks": ["Cd", "H4"],
        "modality": "rgb",
        "dataset_id": "derived-odm-h4-20260717",
        "capture_date": "2026-07-17",
        "cover": catalog.REFERENCE_COVER_MIN,
    }
    assert "d.processing_state = 'published'" in sql
    assert "d.dataset_id <> %(dataset_id)s" in sql
    assert "'YYYY-MM-DD') <> %(capture_date)s" in sql
    assert ">= %(cover)s * ST_Area(b.geom::geography)" in sql
    assert sql.endswith(
        "order by b.boundary_name,"
        " abs((d.capture_start at time zone 'UTC')::date - %(capture_date)s::date),"
        " d.capture_start desc, d.dataset_id"
    )


def test_reference_candidates_leave_out_unlisted_maps_and_reruns_not_promoted() -> None:
    """A rerun is no reference until we promote it, and neither is a map that it replaced.

    The review list of the backfill keeps those maps, so a rerun still gets its own review.
    """

    cursor = _Cursor([])
    catalog.reference_candidates(cursor, "gis", blocks=["Cd"], reviewed=REVIEWED)

    [(sql, _params)] = cursor.executed
    assert "and coalesce(d.record ->> 'stac_listed', 'true') <> 'false'" in sql
    assert (
        "and ( d.record #> '{processing_metadata,odm_run,rerun_of}' is null"
        " or d.record -> 'supersedes' is not null )"
    ) in sql
    listed = _Cursor([])
    catalog.published_orthophotos(listed, "gis")
    assert "stac_listed" not in listed.executed[0][0]
    assert "rerun_of" not in listed.executed[0][0]


def test_the_first_map_that_its_review_did_not_flag_is_the_reference() -> None:
    """A flagged map is passed over. A map with no review, or a failed one, counts as clean."""

    flagged, unreviewed, error = _map("2026-07-03"), _map("2026-06-20"), _map("2026-06-01")
    reviews: dict[str, Mapping[str, Any] | None] = {
        flagged.orthophoto: {"status": "flagged"},
        unreviewed.orthophoto: None,
        error.orthophoto: {"status": "error"},
    }

    chosen = catalog.choose_references(
        {"Cd": [flagged, unreviewed], "H4": [error], "Q": []}, reviews.__getitem__
    )

    assert chosen == {
        "Cd": {"map": unreviewed, "skipped_flagged": [flagged.dataset_id]},
        "H4": {"map": error, "skipped_flagged": []},
    }


def test_a_block_reads_a_bounded_number_of_candidate_reviews() -> None:
    """A block whose first candidates are all flagged gets no reference."""

    maps = [_map("2026-06-01", f"-{index}") for index in range(8)]
    read: list[str] = []

    def review_of(orthophoto: str) -> Mapping[str, Any]:
        """Flag every map, and record each read."""

        read.append(orthophoto)
        return {"status": "flagged"}

    assert catalog.choose_references({"Cd": maps}, review_of) == {}
    assert len(read) == catalog.REFERENCE_CANDIDATES_MAX


class _MissingKey(Exception):
    """A botocore-like error for a missing object."""

    response = {"Error": {"Code": "NoSuchKey"}}


class _Client:
    """Return stored review bodies by key, and raise the given errors."""

    def __init__(self, objects: dict[str, Any]) -> None:
        """Keep the bodies or errors of each key."""

        self.objects = objects

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        """Return one object, or raise its error."""

        value = self.objects[f"s3://{Bucket}/{Key}"]
        if isinstance(value, Exception):
            raise value
        return {"Body": io.BytesIO(json.dumps(value).encode())}


def test_a_review_is_read_beside_its_cog_and_a_missing_one_is_none() -> None:
    """Only a missing object means no review. Other read errors stop the lookup."""

    clean, missing, broken = _map("2026-07-03"), _map("2026-06-20"), _map("2026-06-01")
    client = _Client(
        {
            catalog.quality_review_location(clean.orthophoto): {"status": "clean"},
            catalog.quality_review_location(missing.orthophoto): _MissingKey(),
            catalog.quality_review_location(broken.orthophoto): RuntimeError("timeout"),
        }
    )

    assert catalog.read_review(clean.orthophoto, client) == {"status": "clean"}
    assert catalog.read_review(missing.orthophoto, client) is None
    with pytest.raises(RuntimeError):
        catalog.read_review(broken.orthophoto, client)


def test_find_references_reads_the_catalog_once_and_each_review_once(monkeypatch) -> None:
    """The lookup closes its catalog connection and reads a shared candidate review once."""

    shared = _map("2026-07-03")
    cursor = _Cursor([("Cd", *vars(shared).values()), ("H4", *vars(shared).values())])
    events: list[str] = []

    class Connection:
        """Hand out the cursor and record the end of the transaction."""

        def cursor(self) -> _Cursor:
            """Return the recording cursor."""

            return cursor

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

    reads: list[str] = []

    def read_review(orthophoto: str, client: object) -> None:
        """Record each read, and find no review."""

        reads.append(orthophoto)

    monkeypatch.setattr(catalog.LiveCatalogStore, "from_env", classmethod(lambda cls: Store()))
    monkeypatch.setattr(catalog, "s3_client", lambda profile: object())
    monkeypatch.setattr(catalog, "read_review", read_review)

    chosen = catalog.find_references(["Cd", "H4"], REVIEWED)

    assert {block: found["map"] for block, found in chosen.items()} == {
        "Cd": shared,
        "H4": shared,
    }
    assert reads == [shared.orthophoto]
    assert events == ["rollback", "close"]
