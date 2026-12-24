"""Find the published orthophotos and the reference maps of the orthophoto review.

A published orthophoto is a ``derived_raster`` COG of the live PostGIS catalog with
``processing_state`` ``published`` and a public HTTP asset. A quality hold sets the state to
``needs_review``, so a held map is not published here.

The reference of a block is the published orthophoto of the same modality, closest in capture
date to the reviewed map, that covers at least half of the block, from another capture date,
and that a review qualified for that block. Of two equally close maps the newer comes first. A
map of another season can break the co-registration: on December 24, 2026, a December map of
H5 measured a false 4.9° turn against a September reference, and 0.03° against maps of
December and January. An unlisted map is never a candidate, such as a map that a promoted
rerun replaced, and a rerun that we have not promoted.

A candidate qualifies for a block in one of two ways:

- Our visual review approved the map and did not leave out that block.
- Its quality review is ``clean`` and measured the geometry of that block against its own
  reference.

A map that we rejected, a map with no review, a flagged map, and a map whose review failed are
never references. On December 24, 2026, E flagged a 5.6 m misfit against a map of October
2025 that no review had checked. So an early map is no baseline until a review qualifies it.
Capture dates are the UTC dates of ``capture_start``. The quality review sits beside its COG
at ``quality_review_location``, and our visual review at ``visual_review_location``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
import json
from typing import Any

from common.s3.client import is_missing_object_error
from common.s3.uri import is_s3_uri, parse_s3_uri
from ingestion.catalog.live.catalog import LiveCatalogStore
from ingestion.spatial.spatial_kml import VINEYARD_BLOCK_BOUNDARY_TYPE
from ingestion.storage.s3_clients import MEDIA_READ_PROFILE, s3_client

REFERENCE_COVER_MIN = 0.5
# Most published maps near a capture date have no review yet, so a block looks past them.
REFERENCE_CANDIDATES_MAX = 25
VISUAL_REVIEW_STATUSES = ("approved", "rejected")

_PUBLISHED = """
    d.asset_class = 'derived_raster'
    and d.processing_state = 'published'
    and d.capture_start is not null
    and d.storage_uri like 's3://%%.tif'
    and d.record ->> 'media_type' like '%%cloud-optimized%%'
    and coalesce(d.record ->> 'public_asset_uri', '') like 'http%%'
"""
# A rerun registers with stac_listed false and processing_metadata.odm_run.rerun_of until we
# promote it, and promotion gives it supersedes. Promotion unlists each map that it replaced.
_REFERENCE_LISTED = """
    coalesce(d.record ->> 'stac_listed', 'true') <> 'false'
    and (
        d.record #> '{processing_metadata,odm_run,rerun_of}' is null
        or d.record -> 'supersedes' is not null
    )
"""
_MAP_COLUMNS = """
    d.dataset_id, d.storage_uri, to_char(d.capture_start at time zone 'UTC', 'YYYY-MM-DD'),
    d.modality
"""


@dataclass(frozen=True)
class CatalogMap:
    """One published orthophoto: its dataset, COG URI, UTC capture date, and modality."""

    dataset_id: str
    orthophoto: str
    capture_date: str
    modality: str


def _beside(orthophoto: str, suffix: str) -> str:
    """Return the S3 URI of a JSON file with ``suffix`` beside an orthophoto in S3."""

    if not is_s3_uri(orthophoto):
        raise ValueError(f"give an S3 output for a map outside S3: {orthophoto}")
    folder, _, name = orthophoto.rpartition("/")
    return f"{folder}/{name.removesuffix('.tif').removesuffix('.cog')}.{suffix}.json"


def quality_review_location(orthophoto: str) -> str:
    """Return the S3 URI of the JSON result beside an orthophoto in S3.

    ``.../odm_orthophoto.cog.tif`` gives ``.../odm_orthophoto.quality-review.json``.

    Raises:
        ValueError: If the orthophoto is not an S3 URI.
    """

    return _beside(orthophoto, "quality-review")


def visual_review_location(orthophoto: str) -> str:
    """Return the S3 URI of our visual review beside an orthophoto in S3.

    ``.../odm_orthophoto.cog.tif`` gives ``.../odm_orthophoto.visual-review.json``. The review
    Job writes only the quality review, so it never overwrites our decision.

    Raises:
        ValueError: If the orthophoto is not an S3 URI.
    """

    return _beside(orthophoto, "visual-review")


def published_orthophotos(cursor: Any, schema: str) -> list[CatalogMap]:
    """Return every published orthophoto, newest first."""

    cursor.execute(
        f"""
        select {_MAP_COLUMNS}
        from {schema}.map_catalog_datasets d
        where {_PUBLISHED}
        order by d.capture_start desc, d.dataset_id
        """
    )
    return [CatalogMap(*row) for row in cursor.fetchall()]


def reference_candidates(
    cursor: Any, schema: str, *, blocks: Sequence[str], reviewed: CatalogMap
) -> dict[str, list[CatalogMap]]:
    """Return the possible references of each block, closest in capture date first.

    Args:
        cursor: Cursor of the live catalog.
        schema: Trusted schema of the catalog tables.
        blocks: Names of the vineyard blocks that the reviewed map captured.
        reviewed: The reviewed map. Its dataset and its capture date are left out.
    """

    cursor.execute(
        f"""
        select b.boundary_name, {_MAP_COLUMNS}
        from {schema}.map_catalog_boundaries b
        join {schema}.map_catalog_datasets d
          on ST_Intersects(coalesce(d.footprint, d.geom), b.geom)
        where b.boundary_type = %(block_type)s
          and b.boundary_name = any(%(blocks)s)
          and {_PUBLISHED}
          and {_REFERENCE_LISTED}
          and d.modality = %(modality)s
          and d.dataset_id <> %(dataset_id)s
          and to_char(d.capture_start at time zone 'UTC', 'YYYY-MM-DD') <> %(capture_date)s
          and ST_Area(
                ST_Intersection(ST_MakeValid(coalesce(d.footprint, d.geom)), b.geom)::geography
              ) >= %(cover)s * ST_Area(b.geom::geography)
        order by b.boundary_name,
          abs((d.capture_start at time zone 'UTC')::date - %(capture_date)s::date),
          d.capture_start desc, d.dataset_id
        """,
        {
            "block_type": VINEYARD_BLOCK_BOUNDARY_TYPE,
            "blocks": list(blocks),
            "modality": reviewed.modality,
            "dataset_id": reviewed.dataset_id,
            "capture_date": reviewed.capture_date,
            "cover": REFERENCE_COVER_MIN,
        },
    )
    candidates: dict[str, list[CatalogMap]] = {}
    for block, *columns in cursor.fetchall():
        maps = candidates.setdefault(str(block), [])
        if all(found.dataset_id != columns[0] for found in maps):
            maps.append(CatalogMap(*columns))
    return candidates


def _read_json(location: str, client: Any) -> dict[str, Any] | None:
    """Return the JSON object at an S3 URI, or None when the object is missing."""

    bucket, key = parse_s3_uri(location)
    client = client or s3_client(MEDIA_READ_PROFILE)
    try:
        body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
    except Exception as error:
        if is_missing_object_error(error):
            return None
        raise
    found = json.loads(body)
    return found if isinstance(found, dict) else None


def read_review(orthophoto: str, client: Any = None) -> dict[str, Any] | None:
    """Return the review result of a map in S3, or None when it has none."""

    return _read_json(quality_review_location(orthophoto), client)


def read_visual_review(orthophoto: str, client: Any = None) -> dict[str, Any] | None:
    """Return our visual review of a map in S3, or None when it has none."""

    return _read_json(visual_review_location(orthophoto), client)


def _standing(
    block: str,
    found: CatalogMap,
    review_of: Callable[[str], Mapping[str, Any] | None],
    visual_of: Callable[[str], Mapping[str, Any] | None],
) -> tuple[bool, str]:
    """Return whether a map qualifies as the reference of a block, with its basis or reason.

    The quality review is read only when no visual review decides.
    """

    visual = visual_of(found.orthophoto)
    status = (visual or {}).get("status")
    if status == "rejected":
        return False, "visual_rejected"
    if status == "approved":
        if block in (visual or {}).get("exclude_blocks", ()):
            return False, "block_excluded"
        return True, "visual_review"
    review = review_of(found.orthophoto)
    if review is None:
        return False, "unreviewed"
    if review.get("status") == "flagged":
        return False, "flagged"
    if review.get("status") != "clean":
        return False, "review_error"
    geometry = (review.get("blocks") or {}).get(block, {}).get("geometry") or {}
    if geometry.get("status") != "measured" or geometry.get("flagged"):
        return False, "block_not_measured"
    return True, "quality_review"


def choose_references(
    candidates: Mapping[str, Iterable[CatalogMap]],
    review_of: Callable[[str], Mapping[str, Any] | None],
    visual_of: Callable[[str], Mapping[str, Any] | None],
) -> dict[str, dict[str, Any]]:
    """Pick the reference of each block: the first candidate that a review qualified.

    Args:
        candidates: Possible references of each block, closest in capture date first.
        review_of: Reads the quality review of a map, or None when it has none.
        visual_of: Reads our visual review of a map, or None when it has none.

    Returns:
        For each block with a candidate: ``map``, the chosen map or None, ``qualified_by``,
        ``visual_review`` or ``quality_review`` or None, and ``passed_over``, the dataset ID
        and reason of each candidate before it. A block looks at no more than
        ``REFERENCE_CANDIDATES_MAX`` candidates.
    """

    chosen: dict[str, dict[str, Any]] = {}
    for block, maps in candidates.items():
        passed_over: list[dict[str, str]] = []
        entry: dict[str, Any] = {"map": None, "qualified_by": None, "passed_over": passed_over}
        for found in list(maps)[:REFERENCE_CANDIDATES_MAX]:
            qualified, basis = _standing(block, found, review_of, visual_of)
            if qualified:
                entry.update(map=found, qualified_by=basis)
                break
            passed_over.append({"dataset_id": found.dataset_id, "reason": basis})
        if passed_over or entry["map"] is not None:
            chosen[block] = entry
    return chosen


def find_references(blocks: Sequence[str], reviewed: CatalogMap) -> dict[str, dict[str, Any]]:
    """Look up the reference of each captured block in the live catalog and in S3."""

    store = LiveCatalogStore.from_env()
    try:
        with store.connection.cursor() as cursor:
            candidates = reference_candidates(
                cursor, store.schema, blocks=blocks, reviewed=reviewed
            )
        store.connection.rollback()
    finally:
        store.close()
    client = s3_client(MEDIA_READ_PROFILE)
    reviews: dict[tuple[str, str], Mapping[str, Any] | None] = {}

    def reader(kind: str) -> Callable[[str], Mapping[str, Any] | None]:
        """Return a reader of one kind of review that reads each map once."""

        read = read_review if kind == "quality" else read_visual_review

        def review_of(orthophoto: str) -> Mapping[str, Any] | None:
            if (kind, orthophoto) not in reviews:
                reviews[kind, orthophoto] = read(orthophoto, client)
            return reviews[kind, orthophoto]

        return review_of

    return choose_references(candidates, reader("quality"), reader("visual"))


__all__ = [
    "REFERENCE_CANDIDATES_MAX",
    "REFERENCE_COVER_MIN",
    "VISUAL_REVIEW_STATUSES",
    "CatalogMap",
    "choose_references",
    "find_references",
    "published_orthophotos",
    "quality_review_location",
    "read_review",
    "read_visual_review",
    "reference_candidates",
    "visual_review_location",
]
